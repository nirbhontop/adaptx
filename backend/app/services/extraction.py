"""Evidence-preserving extraction for analyses and ingested documents.

Local mode uses transparent keyword and sentence-pattern rules. Optional LLM
extraction is available when a provider is configured, but every returned
relationship is validated and must point to the sentence from which it came.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Chunk, Document, Node, Relationship
from ..schemas import AnalysisDraft, AnalysisExtractRequest
from .llm import (
    LLM_ANALYSIS_SYSTEM,
    LLM_EXTRACTION_SYSTEM,
    LLMUnavailable,
    LLMValidationError,
    get_llm_client,
)

logger = logging.getLogger(__name__)

# Each rule separates PRIMARY intervention terms from SUPPORTING activities.
# Primary terms describe what the project is for; supporting terms describe how
# it is delivered or what it also touches. A drainage mention inside a land
# restoration project therefore cannot outvote the restoration objective.
INTERVENTION_RULES: list[dict[str, Any]] = [
    {
        "node_id": "int_afforestation",
        "intervention_type": "afforestation_reforestation",
        "label": "Forest restoration / afforestation",
        "primary_patterns": [
            (r"\bafforest\w*", "afforestation", 1.0),
            (r"\breforest\w*", "reforestation", 1.0),
            (r"\btree[- ]?plant\w*", "tree planting", 1.0),
            (r"\bforest restoration\b", "forest restoration", 1.3),
            (r"\bforest rehabilitation\b", "forest rehabilitation", 1.2),
            (
                r"\brestore (?:degraded |native |community |mixed ){0,2}forest\b",
                "restore forest",
                1.2,
            ),
            (r"\bnative forest\b", "native forest", 1.0),
            (r"\bcommunity forest\w*", "community forestry", 1.0),
            (r"\bwoodland\b", "woodland", 0.8),
            (r"\bplantation\w*", "plantation", 0.9),
            (r"\bnative tree species\b", "native tree species", 0.9),
        ],
        "supporting_patterns": [
            (r"\bcarbon (?:sequestration|storage|capture)|sequester carbon", "carbon storage"),
            (r"\bwatershed\b", "watershed"),
            (r"\bbiodiversity\b", "biodiversity"),
            (r"\bsoil erosion\b", "soil erosion"),
            (r"\bdry[- ]season (?:water|flow)", "dry-season water"),
        ],
    },
    {
        "node_id": "int_hydropower",
        "intervention_type": "hydropower",
        "label": "Hydropower development",
        "primary_patterns": [
            (r"\bhydropower\b", "hydropower", 1.3),
            (r"\bhydro[- ]?electric\b", "hydro-electric", 1.3),
            (r"\bhydro dam\b", "hydro dam", 1.2),
            (r"\bdams?\b", "dam", 0.8),
            (r"\breservoirs?\b", "reservoir", 0.7),
            (r"\brun[- ]of[- ]river\b", "run-of-river", 1.2),
            (r"\bhydropower plant\b", "hydropower plant", 1.2),
        ],
        "supporting_patterns": [
            (r"\belectricity generation\b", "electricity generation"),
            (r"\benergy supply\b", "energy supply"),
        ],
    },
    {
        "node_id": "int_flood_embankment",
        "intervention_type": "flood_protection",
        "label": "Flood protection infrastructure",
        "primary_patterns": [
            (r"\bembankments?\b", "embankment", 1.2),
            (r"\blevees?\b", "levee", 1.2),
            (r"\bdykes?\b", "dyke", 1.2),
            (r"\bflood walls?\b", "flood wall", 1.2),
            (r"\bflood protection\b", "flood protection", 1.3),
            (r"\bflood control\b", "flood control", 1.3),
            (r"\bflood mitigation\b", "flood mitigation", 1.2),
            (r"\briver training\b", "river training", 1.0),
        ],
        "supporting_patterns": [
            (r"\bflood risk\b", "flood risk"),
            (r"\bmonsoon\b", "monsoon"),
            (r"\bfloodplain\b", "floodplain"),
        ],
    },
    {
        "node_id": "int_agricultural_adaptation",
        "intervention_type": "agricultural_adaptation",
        "label": "Agricultural adaptation",
        "primary_patterns": [
            (r"\bconservation agriculture\b", "conservation agriculture", 1.3),
            (r"\bclimate[- ]smart agriculture\b", "climate-smart agriculture", 1.3),
            (r"\bclimate[- ]resilient agriculture\b", "climate-resilient agriculture", 1.3),
            (r"\bagroforestry\b", "agroforestry", 1.1),
            (r"\bsoil conservation\b", "soil conservation", 1.0),
            (r"\bcrop diversification\b", "crop diversification", 1.2),
            (r"\bwater harvesting\b", "water harvesting", 1.1),
            (r"\birrigation efficiency\b", "irrigation efficiency", 1.1),
            (r"\bagricultural adaptation\b", "agricultural adaptation", 1.3),
            (r"\bsustainable farming\b", "sustainable farming", 1.0),
            (r"\bdrought[- ]resistant crops?\b", "drought-resistant crops", 1.1),
        ],
        "supporting_patterns": [
            (r"\bcrop yield\b", "crop yield"),
            (r"\bfarm income\b", "farm income"),
            (r"\bfood security\b", "food security"),
            (r"\bsoil moisture\b", "soil moisture"),
        ],
    },
    {
        "node_id": "int_urban_drainage",
        "intervention_type": "urban_drainage",
        "label": "Urban drainage development",
        # A drainage word alone is not an urban drainage project. The primary
        # terms only count inside an explicit urban/stormwater context.
        "context_patterns": [
            r"\burban\b",
            r"\bcity\b",
            r"\bcities\b",
            r"\bmunicipal\w*",
            r"\btown\b",
            r"\bstreet\b",
            r"\bvalley\b",
            r"\bkathmandu\b",
            r"\bstormwater\b",
            r"\bsewer\w*",
        ],
        "primary_patterns": [
            (r"\burban drainage\b", "urban drainage", 1.5),
            (r"\bstormwater\b", "stormwater", 1.4),
            (r"\bsewer\w*", "sewer", 1.3),
            (r"\burban flood\w*", "urban flooding", 1.4),
            (r"\bwaterlogging\b", "waterlogging", 1.2),
            (r"\bpermeable (?:surface|pavement)\b", "permeable surfaces", 1.1),
            (r"\brain gardens?\b", "rain garden", 1.2),
            (r"\bblue[- ]green\b", "blue-green infrastructure", 1.1),
            (
                r"\bdrainage (?:system|network|upgrade|improvement|development|infrastructure|master plan)\b",
                "drainage system",
                0.8,
            ),
            (r"\bflood drainage\b", "flood drainage", 0.9),
            (r"\bdrain(?:age|s|ed)?\b", "drainage", 0.5),
        ],
        "supporting_patterns": [
            (r"\brunoff\b", "runoff"),
            (r"\bwastewater\b", "wastewater"),
            (r"\bflood risk\b", "flood risk"),
        ],
    },
    {
        "node_id": "int_urban_cooling",
        "intervention_type": "urban_cooling",
        "label": "Urban cooling / green infrastructure",
        "context_patterns": [
            r"\burban\b",
            r"\bcity\b",
            r"\bcities\b",
            r"\bmunicipal\w*",
            r"\btown\b",
            r"\bstreet\b",
            r"\bward\b",
        ],
        "primary_patterns": [
            (r"\burban (?:tree|greening|cooling|heat)\w*", "urban greening", 1.2),
            (r"\bgreen (?:roof|infrastructure|space)\w*", "green infrastructure", 1.2),
            (r"\bshade trees?\b", "shade trees", 1.1),
            (r"\bstreet trees?\b", "street trees", 1.1),
            (r"\bcool roofs?\b", "cool roofs", 1.1),
            (r"\bheat action\b", "heat action plan", 1.1),
        ],
        "supporting_patterns": [
            (r"\bheatwave\b", "heatwave"),
            (r"\btemperature\b", "temperature"),
            (r"\bpublic health\b", "public health"),
        ],
    },
    {
        "node_id": "int_himalayan_roads",
        "intervention_type": "road_development",
        "label": "Himalayan road development",
        "primary_patterns": [
            (r"\broads?\b", "road", 1.0),
            (r"\bhighway\w*", "highway", 1.1),
            (r"\broad corridor\b", "road corridor", 1.1),
            (r"\btunnels?\b", "tunnel", 0.8),
            (r"\bgravel road\b", "gravel road", 1.2),
            (r"\ball[- ]weather\b", "all-weather road", 1.0),
            (r"\bcut[- ]and[- ]fill\b", "cut-and-fill", 1.1),
            (r"\bbio[- ]?engineer\w*", "bioengineering", 1.0),
            (r"\bslope stabil\w*", "slope stabilisation", 1.0),
        ],
        "supporting_patterns": [
            (r"\bmarket access\b", "market access"),
            (r"\bconnectivity\b", "connectivity"),
            (r"\blandslide\b", "landslide"),
            (r"\bsediment\b", "sediment"),
        ],
    },
    {
        "node_id": "int_wetland_restoration",
        "intervention_type": "wetland_restoration",
        "label": "Wetland restoration",
        "primary_patterns": [
            (r"\bwetland restoration\b", "wetland restoration", 1.4),
            (r"\bwetland rehabilitation\b", "wetland rehabilitation", 1.3),
            (r"\bpeatland restoration\b", "peatland restoration", 1.4),
            (r"\bmarsh restoration\b", "marsh restoration", 1.3),
            (r"\brestore (?:the )?wetland\b", "restore wetland", 1.3),
            (r"\bfloodplain restoration\b", "floodplain restoration", 1.2),
            (r"\bwetland creation\b", "wetland creation", 1.1),
        ],
        "supporting_patterns": [
            (r"\bbiodiversity\b", "biodiversity"),
            (r"\bwater quality\b", "water quality"),
            (r"\bflood storage\b", "flood storage"),
        ],
    },
    {
        "node_id": "int_solar_energy",
        "intervention_type": "solar_energy",
        "label": "Utility-scale solar energy",
        "primary_patterns": [
            (r"\bsolar (?:farm|park|energy|photovoltaic|pv)\b", "solar energy", 1.3),
            (r"\bphotovoltaic\b", "photovoltaic", 1.3),
            (r"\butility[- ]scale solar\b", "utility-scale solar", 1.4),
            (r"\brenewable energy infrastructure\b", "renewable energy infrastructure", 1.0),
        ],
        "supporting_patterns": [
            (r"\belectricity\b", "electricity"),
            (r"\bgrid\b", "grid"),
            (r"\benergy access\b", "energy access"),
        ],
    },
    {
        "node_id": "int_land_restoration",
        "intervention_type": "land_restoration",
        "label": "Land restoration",
        "primary_patterns": [
            (r"\bland restoration\b", "land restoration", 1.6),
            (
                r"\brestore (?:[0-9][\d,]*[- ]?acres?|degraded|contaminated|polluted|industrial|brownfield|abandoned|mine|quarry)[^.]{0,60}\bland\b",
                "restore degraded or polluted land",
                1.4,
            ),
            (
                r"\b(?:degraded|contaminated|polluted|industrial|brownfield|abandoned|mine|quarry) land\b",
                "degraded or polluted land",
                1.4,
            ),
            (
                r"\bindustrial(?:ly)? (?:polluted|contaminated|degraded) land\b",
                "industrially polluted land",
                1.6,
            ),
            (r"\bindustrial (?:site|land) restoration\b", "industrial site restoration", 1.6),
            (r"\bland rehabilitation\b", "land rehabilitation", 1.4),
            (r"\bland reclamation\b", "land reclamation", 1.0),
            (r"\brestore \d[\d,]*[- ]?acres?\b", "large-scale land restoration", 1.2),
            (
                r"\b\d[\d,]*[- ]?acres? (?:of )?(?:degraded|contaminated|polluted|industrial|brownfield)\b",
                "restoration scale in acres",
                1.3,
            ),
            (r"\bland (?:and soil )?remediation\b", "land and soil remediation", 1.5),
            (
                r"\bprimary objective[^.]{0,100}\b(?:land|soil|remediation|restoration)\b",
                "stated primary restoration objective",
                1.2,
            ),
        ],
        "supporting_patterns": [
            (r"\bdrainage\b", "drainage"),
            (r"\bwastewater\b", "wastewater management"),
            (r"\bgroundwater\b", "groundwater"),
            (r"\bvegetation\b", "vegetation"),
            (r"\brunoff\b", "runoff"),
            (r"\bsoil\b", "soil"),
            (r"\bbiodiversity\b", "biodiversity"),
        ],
    },
    {
        "node_id": "int_soil_remediation",
        "intervention_type": "soil_remediation",
        "label": "Soil remediation",
        "primary_patterns": [
            (r"\bsoil remediation\b", "soil remediation", 1.6),
            (r"\bsoil (?:cleanup|clean-up)\b", "soil cleanup", 1.5),
            (r"\bsoil (?:restoration|rehabilitation)\b", "soil restoration", 1.2),
            (r"\bremediat(?:e|ion|ing) (?:of )?(?:the )?soil\b", "remediate soil", 1.4),
            (r"\bsoil contamination\b", "soil contamination", 1.4),
            (r"\bcontaminated soil\b", "contaminated soil", 1.3),
            (
                r"\b(?:remove|removal|excavat\w*) (?:of )?contaminated soil\b",
                "remove contaminated soil",
                1.5,
            ),
            (r"\bsoil treatment\b", "soil treatment", 1.2),
            (r"\bheavy[- ]metal\w*\b", "heavy metals", 0.8),
            (r"\bchemical residues?\b", "chemical residues", 0.8),
        ],
        "supporting_patterns": [
            (r"\bdrainage\b", "drainage"),
            (r"\bwastewater\b", "wastewater"),
            (r"\bgroundwater\b", "groundwater"),
            (r"\bvegetation\b", "vegetation"),
        ],
    },
    {
        "node_id": "int_industrial_pollution_remediation",
        "intervention_type": "industrial_pollution_remediation",
        "label": "Industrial pollution remediation",
        "primary_patterns": [
            (r"\bindustrial pollution remediation\b", "industrial pollution remediation", 1.7),
            (r"\bindustrial contamination remediation\b", "industrial contamination remediation", 1.7),
            (r"\bindustrial pollution (?:cleanup|clean-up|control)\b", "industrial pollution cleanup", 1.6),
            (r"\bindustrial (?:waste|effluent|sludge) (?:cleanup|clean-up|remediation|treatment)\b", "industrial waste treatment", 1.4),
            (r"\bchemical (?:contamination|pollution) remediation\b", "chemical contamination remediation", 1.5),
            (r"\btoxic (?:site|waste) remediation\b", "toxic site remediation", 1.5),
            (r"\blegacy pollution\b", "legacy pollution", 1.2),
            (r"\bremediat(?:e|ion) (?:of )?industrial\b", "remediate industrial pollution", 1.4),
        ],
        "supporting_patterns": [
            (r"\bheavy[- ]metal\w*\b", "heavy metals"),
            (r"\bsoil\b", "soil"),
            (r"\bgroundwater\b", "groundwater"),
            (r"\beffluent\b", "effluent"),
        ],
    },
    {
        "node_id": "int_ecological_restoration",
        "intervention_type": "ecological_restoration",
        "label": "Ecological restoration",
        "primary_patterns": [
            (r"\becological restoration\b", "ecological restoration", 1.6),
            (r"\becosystem restoration\b", "ecosystem restoration", 1.6),
            (r"\bhabitat restoration\b", "habitat restoration", 1.4),
            (
                r"\bnative (?:vegetation|species) (?:restoration|re-?establishment)\b",
                "native vegetation restoration",
                1.3,
            ),
            (r"\brestore (?:native )?(?:ecosystem|habitat|biodiversity)\b", "restore ecosystem", 1.3),
            (r"\brewilding\b", "rewilding", 1.2),
            (r"\bbiodiversity restoration\b", "biodiversity restoration", 1.2),
        ],
        "supporting_patterns": [
            (r"\bnative species\b", "native species"),
            (r"\bbiodiversity\b", "biodiversity"),
            (r"\bvegetation cover\b", "vegetation cover"),
        ],
    },
    {
        "node_id": "int_wastewater_treatment",
        "intervention_type": "wastewater_treatment",
        "label": "Wastewater treatment",
        "primary_patterns": [
            (r"\bwastewater treatment\b", "wastewater treatment", 1.6),
            (r"\bsewage treatment\b", "sewage treatment", 1.6),
            (r"\bwater treatment plant\b", "water treatment plant", 1.3),
            (r"\beffluent treatment\b", "effluent treatment", 1.4),
            (r"\bindustrial wastewater\b", "industrial wastewater", 1.3),
            (r"\bwastewater management\b", "wastewater management", 1.2),
            (r"\bconstructed wetlands?\b", "constructed wetland", 1.1),
            (r"\bseptic\b", "septic system", 0.9),
            (r"\bwaste stabilization\b", "waste stabilisation", 1.0),
            (r"\bpollutant removal\b", "pollutant removal", 1.0),
        ],
        "supporting_patterns": [
            (r"\bdrainage\b", "drainage"),
            (r"\bsewer\w*", "sewer"),
            (r"\bwater quality\b", "water quality"),
            (r"\bpollutant load\b", "pollutant load"),
            (r"\breuse\b", "reuse"),
        ],
    },
]

INTERVENTION_BY_TYPE: dict[str, dict[str, Any]] = {
    rule["intervention_type"]: rule for rule in INTERVENTION_RULES
}
INTERVENTION_ALIASES: dict[str, str] = {
    "forest_restoration": "afforestation_reforestation",
    "flood_adaptation": "flood_protection",
    "water_supply": "wastewater_treatment",
}
# Categories in the same group describe the same remediation objective at
# different levels of specificity. Disagreement inside a group is not treated
# as a competing project.
COMPATIBLE_CATEGORY_GROUPS: list[set[str]] = [
    {
        "land_restoration",
        "soil_remediation",
        "industrial_pollution_remediation",
        "ecological_restoration",
    },
]


def canonical_intervention_type(value: str | None) -> str | None:
    """Return a supported canonical intervention type, or None."""
    if not value:
        return None
    cleaned = re.sub(r"[\s-]+", "_", value.strip().lower())
    cleaned = INTERVENTION_ALIASES.get(cleaned, cleaned)
    return cleaned if cleaned in INTERVENTION_BY_TYPE else None


def canonical_node_for_intervention(value: str | None) -> str | None:
    """Return the graph node that belongs to an intervention type."""
    canonical = canonical_intervention_type(value)
    if canonical is None:
        return None
    return str(INTERVENTION_BY_TYPE[canonical]["node_id"])


def supported_intervention_types() -> list[str]:
    return [rule["intervention_type"] for rule in INTERVENTION_RULES]

BENEFIT_RULES = [
    (r"\bcarbon (?:sequestration|storage|capture)|sequester carbon|\bcarbon sink", "Carbon storage / sequestration"),
    (r"\bflood(?:ing)? (?:risk|protection|reduction)|reduce flood", "Flood-risk reduction"),
    (r"\bwater (?:security|availability|supply)|groundwater recharge|dry[- ]season", "Water security"),
    (r"\bbiodiversity|habitat|species|ecosystem health", "Biodiversity and ecosystem health"),
    (r"\bfood security|crop yield|agricultural resilience|farm income", "Food and livelihood security"),
    (r"\bclean energy|renewable energy|hydropower|electricity generation|fossil fuel", "Low-carbon energy"),
    (r"\bheat(?:wave)?|cooling|urban heat", "Heat-risk reduction"),
    (r"\blivelihood|income|jobs|poverty", "Livelihood benefits"),
]

ECOSYSTEM_RULES = [
    (r"\bhimalay|mountain|mid[- ]hill|middle hill", "Himalayan watershed"),
    (r"\bterai|terai|floodplain|river basin|watershed|catchment", "River basin / floodplain"),
    (r"\bforest|woodland|community forest|plantation", "Forest"),
    (r"\bwetland|marsh|peat|fen", "Wetland"),
    (r"\burban|city|municipal|town|kathmandu", "Urban"),
    (r"\bagricultur|crop|farmland|agroecosystem", "Agroecosystem"),
    (r"\briver|stream|freshwater", "River"),
]

VARIABLE_RULES: dict[str, list[str]] = {
    "int_afforestation": [
        "Evapotranspiration",
        "Annual water yield",
        "Carbon storage",
        "Groundwater recharge",
        "Soil salinity",
    ],
    "int_hydropower": [
        "Sediment transport",
        "River connectivity",
        "Reservoir methane emissions",
        "Water availability",
    ],
    "int_flood_embankment": [
        "Downstream flood risk",
        "Floodplain connectivity",
        "Floodplain habitat",
    ],
    "int_agricultural_adaptation": [
        "Soil organic carbon",
        "Crop yield",
        "Soil moisture",
    ],
    "int_urban_drainage": [
        "Stormwater runoff",
        "Peak discharge",
        "Urban heat",
        "Green space",
        "Urban water quality",
    ],
    "int_urban_cooling": [
        "Urban temperature",
        "Heat exposure",
        "Urban water demand",
        "Cooling energy demand",
    ],
    "int_himalayan_roads": [
        "Landslide risk",
        "Sediment yield",
        "Habitat fragmentation",
        "Market access",
        "Road connectivity",
    ],
    "int_wetland_restoration": [
        "Flood peak",
        "Wetland methane emissions",
        "Water quality",
        "Biodiversity",
    ],
    "int_solar_energy": [
        "Land-use change",
        "Terrestrial carbon",
        "Habitat quality",
        "Energy supply",
    ],
    "int_land_restoration": [
        "Soil contamination",
        "Soil organic carbon",
        "Vegetation cover",
        "Groundwater quality",
        "Biodiversity",
    ],
    "int_soil_remediation": [
        "Soil contaminant concentration",
        "Soil organic carbon",
        "Soil erosion",
        "Groundwater quality",
        "Vegetation establishment",
    ],
    "int_industrial_pollution_remediation": [
        "Soil contaminant concentration",
        "Groundwater contamination",
        "Surface-water quality",
        "Air quality",
        "Ecological recovery",
    ],
    "int_ecological_restoration": [
        "Habitat quality",
        "Native vegetation cover",
        "Biodiversity",
        "Soil retention",
        "Water quality",
    ],
    "int_wastewater_treatment": [
        "Pollutant load",
        "Water quality",
        "Treatment reliability",
        "Downstream exposure",
        "Energy demand",
    ],
}

POPULATION_RULES: dict[str, list[str]] = {
    "int_afforestation": ["Downstream farming households", "Downstream communities"],
    "int_hydropower": ["Downstream communities", "Fishing communities"],
    "int_flood_embankment": ["Downstream communities", "Floodplain residents"],
    "int_agricultural_adaptation": ["Farming households"],
    "int_urban_drainage": ["Urban residents", "Downstream communities"],
    "int_urban_cooling": ["Urban residents"],
    "int_himalayan_roads": ["Remote hill communities", "Downstream communities"],
    "int_wetland_restoration": ["Wetland-dependent households", "Fishing communities"],
    "int_solar_energy": ["Land-dependent communities", "Local ecosystems"],
    "int_land_restoration": ["Local communities", "Downstream communities"],
    "int_soil_remediation": ["Local communities", "Farm households"],
    "int_industrial_pollution_remediation": ["Local communities", "Workers and residents"],
    "int_ecological_restoration": ["Local communities", "Indigenous and forest-dependent groups"],
    "int_wastewater_treatment": ["Urban residents", "Downstream communities"],
}

LOCATION_TERMS = [
    "Nepal",
    "Koshi",
    "Kosi",
    "Gandaki",
    "Karnali",
    "Kathmandu",
    "Kavre",
    "Roshi Khola",
    "Terai",
    "Middle Hills",
    "mid-hills",
    "Himalaya",
    "Hindu Kush",
    "Bagmati",
    "Lumbini",
    "Sudurpashchim",
    "Parsa",
    "Bara",
    "Birgunj",
    "Chitwan",
    "Makwanpur",
]

CAUSAL_PATTERNS = [
    (
        re.compile(
            r"(?P<subject>[\w][\w\s,/\-()]{2,90}?)\s+"
            r"(?P<verb>significantly\s+)?(?P<direction>increase[sd]?|raise[sd]?|enhance[sd]?|improve[sd]?|promote[sd]?|"
            r"decrease[sd]?|reduce[sd]?|lower(?:ed|s)?|decline[sd]?|diminish(?:ed|es)?)\s+"
            r"(?:the\s+)?(?P<object>[\w][\w\s,/\-()]{2,100}?)(?=[.;]|$)",
            re.IGNORECASE,
        ),
        "directional",
    ),
    (
        re.compile(
            r"(?P<subject>[\w][\w\s,/\-()]{2,90}?)\s+"
            r"(?P<verb>led to|leads to|resulted in|results in|caused|causes|contributed to|contributes to)\s+"
            r"(?P<object>[\w][\w\s,/\-()]{2,100}?)(?=[.;]|$)",
            re.IGNORECASE,
        ),
        "causal_verb",
    ),
    (
        re.compile(
            r"(?P<subject>[\w][\w\s,/\-()]{2,90}?)\s+"
            r"(?P<verb>influences?|affects?|modifies?|alters?)\s+"
            r"(?P<object>[\w][\w\s,/\-()]{2,100}?)(?=[.;]|$)",
            re.IGNORECASE,
        ),
        "influence",
    ),
]

BAD_SUBJECTS = {
    "it",
    "this",
    "these",
    "those",
    "they",
    "we",
    "our",
    "the study",
    "this study",
    "results",
    "these results",
    "however",
    "although",
}


class LLMRelationship(BaseModel):
    subject: str
    subject_type: str = "entity"
    target: str
    target_type: str = "entity"
    relation_type: str
    evidence_class: str
    confidence: float = Field(ge=0, le=1)
    excerpt: str
    conditions: list[str] = Field(default_factory=list)
    geographic_scope: str = "unstated"
    temporal_scope: str = "unstated"


class LLMRelationshipList(BaseModel):
    relationships: list[LLMRelationship] = Field(default_factory=list)


class LLMAnalysisDraft(BaseModel):
    title: str
    intervention_type: str
    intended_benefits: list[str] = Field(default_factory=list)
    location: str
    country: str
    ecosystems: list[str] = Field(default_factory=list)
    environmental_variables: list[str] = Field(default_factory=list)
    affected_populations: list[str] = Field(default_factory=list)
    time_horizon_years: int = 20
    estimated_budget_npr: float | None = Field(default=None, ge=0)
    implementation_duration_years: int | None = Field(default=None, ge=1, le=100)
    target_population: int | None = Field(default=None, ge=0)
    assumptions: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0, le=1)
    notes: list[str] = Field(default_factory=list)


_SCALE_FACTORS = {
    "thousand": 1_000.0,
    "lakh": 100_000.0,
    "million": 1_000_000.0,
    "crore": 10_000_000.0,
    "billion": 1_000_000_000.0,
}


def _to_number(raw: str, scale: str | None) -> float | None:
    try:
        value = float(raw.replace(",", "").strip())
    except ValueError:
        return None
    if scale:
        value *= _SCALE_FACTORS.get(scale.lower(), 1.0)
    return value if value > 0 else None


def _parse_budget(text: str) -> float | None:
    patterns = [
        r"(?:npr|rs\.?|rupees?)\s*([0-9][0-9,.]*)\s*(thousand|lakh|million|crore|billion)?",
        r"([0-9][0-9,.]*)\s*(thousand|lakh|million|crore|billion)\s*(?:npr|rupees|rs)\b",
        r"budget[^.\n]{0,40}?([0-9][0-9,.]*)\s*(thousand|lakh|million|crore|billion)?",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            value = _to_number(match.group(1), match.group(2))
            if value is not None:
                return round(min(value, 1_000_000_000_000.0), 2)
    return None


def _parse_duration(text: str) -> int | None:
    patterns = [
        r"(?:implementation|construction|build|delivery|duration)[^.\n]{0,40}?(\d{1,2})\s*[- ]?\s*years?",
        r"(\d{1,2})\s*[- ]year\s*(?:implementation|construction|programme|project|build|works?)",
        r"(?:over|across|within|spanning|lasting|phased over)[^.\n]{0,30}?(\d{1,2})\s*[- ]?\s*years?",
        r"(?:programme|program|project|scheme)\s+(?:of|over|lasting|running)\s+(\d{1,2})\s*[- ]?\s*years?",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            value = int(match.group(1))
            if 1 <= value <= 100:
                return value
    return None


def _parse_target_population(text: str) -> int | None:
    patterns = [
        r"([0-9][0-9,.]*)\s*(thousand|lakh|million)?\s*(?:people|residents|citizens|population)",
        r"(?:target|serve|benefit|protect)[^.\n]{0,40}?([0-9][0-9,.]*)\s*(thousand|lakh|million)?\s*(?:people|residents|citizens|population)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            value = _to_number(match.group(1), match.group(2))
            if value is not None:
                return int(min(value, 1_000_000_000))
    return None


@dataclass
class InterventionClassification:
    """Primary-objective classification with an explicit review state."""

    rule: dict[str, Any] | None
    confidence: float
    score: float
    basis: list[str] = field(default_factory=list)
    supporting_activities: list[str] = field(default_factory=list)
    ambiguity_flags: list[str] = field(default_factory=list)
    requires_manual_review: bool = False
    manual_override: bool = False
    alternatives: list[dict[str, Any]] = field(default_factory=list)

    def metadata(self) -> dict[str, Any]:
        return {
            "intervention_type": self.rule["intervention_type"] if self.rule else "unclassified",
            "label": self.rule["label"] if self.rule else "Unclassified",
            "confidence": round(self.confidence, 3),
            "score": round(self.score, 3),
            "basis": self.basis,
            "supporting_activities": self.supporting_activities,
            "ambiguity_flags": self.ambiguity_flags,
            "requires_manual_review": self.requires_manual_review,
            "manual_override": self.manual_override,
            "alternatives": self.alternatives,
            "method": "weighted-primary-objective-v2",
        }


_OBJECTIVE_PATTERN = re.compile(
    r"\b(?:primary|main|overall|principal)\s+(?:objective|goal|purpose)\b"
    r"|\baims?\s+to\b|\bintends?\s+to\b|\bdesigned\s+to\b|\bgoal\s+is\b",
    re.IGNORECASE,
)


def _rule_hits(
    text: str, rule: dict[str, Any]
) -> tuple[float, list[tuple[str, float]], list[tuple[str, float]], bool]:
    """Score one rule. Context-gated rules cannot earn primary credit outside context."""
    context_ok = True
    context_patterns = rule.get("context_patterns") or []
    if context_patterns:
        context_ok = any(re.search(pattern, text, re.IGNORECASE) for pattern in context_patterns)

    primary: list[tuple[str, float]] = []
    supporting: list[tuple[str, float]] = []
    for pattern, label, weight in rule.get("primary_patterns", []):
        if re.search(pattern, text, re.IGNORECASE):
            if context_ok:
                primary.append((str(label), float(weight)))
            else:
                # Mentioned, but without the context that would make it the
                # project's primary objective. Keep it as a secondary signal.
                supporting.append((str(label), 0.05))
    for pattern, label in rule.get("supporting_patterns", []):
        if re.search(pattern, text, re.IGNORECASE):
            supporting.append((str(label), 0.05))

    primary_score = sum(weight for _, weight in primary)
    support_score = min(0.45, 0.06 * len(supporting))
    return primary_score + support_score, primary, supporting, context_ok


def classify_intervention(
    text: str, explicit_type: str | None = None
) -> InterventionClassification:
    """Classify by weighted PRIMARY objective, not by isolated keywords.

    The highest primary-objective score wins. Supporting terms are recorded but
    cannot turn a restoration project into a drainage project. When two
    incompatible objectives are close, or the winning evidence is weak, the
    result is flagged for manual confirmation.
    """
    scored: list[tuple[dict[str, Any], float, list[tuple[str, float]], list[tuple[str, float]], bool]] = []
    for rule in INTERVENTION_RULES:
        score, primary, supporting, context_ok = _rule_hits(text, rule)
        if primary:
            scored.append((rule, score, primary, supporting, context_ok))
        elif supporting:
            scored.append((rule, 0.0, primary, supporting, context_ok))
    scored.sort(key=lambda item: (-item[1], item[0]["intervention_type"]))

    ranked = [item for item in scored if item[1] > 0]
    top = ranked[0] if ranked else None
    second = ranked[1] if len(ranked) > 1 else None

    requested = explicit_type.strip() if explicit_type else None
    requested_canonical = canonical_intervention_type(requested)
    invalid_request = bool(requested and requested_canonical is None and requested.lower() != "unclassified")

    if top is None:
        flags = ["No supported primary intervention objective matched the description."]
        if invalid_request:
            flags.append(f"Requested category '{requested}' is not supported and was ignored.")
        return InterventionClassification(
            rule=None,
            confidence=0.0,
            score=0.0,
            basis=[],
            supporting_activities=[],
            ambiguity_flags=flags,
            requires_manual_review=True,
            alternatives=[],
        )

    top_rule, top_score, top_primary, top_supporting, _ = top
    top_primary_score = sum(weight for _, weight in top_primary)
    second_primary_score = (
        sum(weight for _, weight in second[2]) if second is not None else 0.0
    )
    confidence = min(0.97, 0.42 + 0.18 * top_primary_score + 0.02 * min(len(top_supporting), 6))

    top_group = next(
        (
            group
            for group in COMPATIBLE_CATEGORY_GROUPS
            if top_rule["intervention_type"] in group
        ),
        None,
    )
    second_same_group = bool(
        second and top_group and second[0]["intervention_type"] in top_group
    )

    basis = [label for label, _ in top_primary]
    if _OBJECTIVE_PATTERN.search(text):
        basis.append("explicit objective statement in description")

    supporting_activities: list[str] = []
    for label, _ in top_supporting:
        if label not in supporting_activities:
            supporting_activities.append(label)

    ambiguity_flags: list[str] = []
    # Mentions of another family are retained as context, not as the category.
    for rule, score, primary, supporting, _ in scored:
        if rule["intervention_type"] == top_rule["intervention_type"]:
            continue
        mentions = [label for label, _ in primary] + [label for label, _ in supporting]
        if not mentions:
            continue
        primary_mentions = [label for label, _ in primary]
        if primary_mentions:
            ambiguity_flags.append(
                f"{rule['label']} terms appear as a secondary or supporting activity: "
                + ", ".join(primary_mentions[:4])
                + ". The primary objective remains "
                + top_rule["label"]
                + "."
            )
        for label in mentions:
            if label not in supporting_activities:
                supporting_activities.append(label)

    requires_review = top_primary_score < 0.9 or confidence < 0.58
    if (
        second is not None
        and second_primary_score >= 0.6 * max(top_primary_score, 1e-6)
        and not second_same_group
    ):
        requires_review = True
        ambiguity_flags.append(
            f"Competing primary objectives matched: {top_rule['label']} and "
            f"{second[0]['label']}. Manual category confirmation is required."
        )
    elif second is not None and second_primary_score > 0 and second_same_group:
        ambiguity_flags.append(
            f"Related remediation category also matched ({second[0]['label']}); "
            f"the broader primary objective {top_rule['label']} was retained."
        )

    if top_primary_score < 0.9:
        ambiguity_flags.append(
            "Only weak or indirect objective evidence was found; confirm the category manually."
        )
    if invalid_request:
        ambiguity_flags.append(
            f"Requested category '{requested}' is not supported and was ignored."
        )
        requires_review = True

    alternatives = [
        {
            "intervention_type": item[0]["intervention_type"],
            "label": item[0]["label"],
            "score": round(item[1], 3),
            "confidence": round(
                min(
                    0.97,
                    0.42
                    + 0.18 * sum(weight for _, weight in item[2])
                    + 0.02 * min(len(item[3]), 6),
                ),
                3,
            ),
        }
        for item in ranked[:3]
    ]

    rule = top_rule
    manual_override = False

    # An explicit user category is authoritative. It is never silently replaced
    # by the text classifier; disagreement is recorded for review.
    if requested_canonical is not None and requested_canonical != "unclassified":
        explicit_rule = INTERVENTION_BY_TYPE[requested_canonical]
        manual_override = requested_canonical != top_rule["intervention_type"]
        rule = explicit_rule
        confidence = 1.0
        requires_review = False
        basis = [f"user-selected category: {explicit_rule['label']}"] + basis
        if manual_override:
            ambiguity_flags.append(
                f"User-selected category {explicit_rule['label']} was retained. "
                f"Description terms otherwise point to {top_rule['label']}; "
                "confirm the description matches the selected category."
            )
    elif requested and requested.lower() == "unclassified":
        manual_override = True
        requires_review = True
        ambiguity_flags.append("User explicitly left the category unclassified.")

    return InterventionClassification(
        rule=rule,
        confidence=confidence if rule else 0.0,
        score=top_score,
        basis=basis,
        supporting_activities=supporting_activities,
        ambiguity_flags=ambiguity_flags,
        requires_manual_review=requires_review,
        manual_override=manual_override,
        alternatives=alternatives,
    )


def _match_intervention(text: str) -> tuple[dict[str, Any] | None, float]:
    """Backward-compatible wrapper around the primary-objective classifier."""
    result = classify_intervention(text)
    return result.rule, result.confidence


def _match_terms(text: str, rules: list[tuple[str, str]]) -> list[str]:
    lower = text.lower()
    found = []
    for pattern, label in rules:
        if re.search(pattern, lower, re.IGNORECASE) and label not in found:
            found.append(label)
    return found


def _detect_location(text: str) -> str:
    lowered = text.lower()
    if re.search(r"\bparsa\b", lowered) and re.search(r"\bbara\b", lowered):
        return "Parsa–Bara, Nepal"
    for term in LOCATION_TERMS:
        if re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE):
            if term in {"Koshi", "Kosi", "Gandaki", "Karnali"}:
                return f"{term} Basin, Nepal"
            if term == "Terai":
                return "Terai, Nepal"
            if term in {"Middle Hills", "mid-hills"}:
                return "Nepal Middle Hills"
            if term == "Himalaya":
                return "Himalaya"
            if term in {"Parsa", "Bara", "Birgunj", "Chitwan", "Makwanpur"}:
                return f"{term}, Nepal"
            return term
    return "Nepal (default research mode)"


def _local_analysis(req: AnalysisExtractRequest) -> AnalysisDraft:
    text = req.intervention_text.strip()
    classification = classify_intervention(text, req.intervention_type)
    rule = classification.rule
    location = req.location or _detect_location(text)
    country = "Nepal" if "nepal" in location.lower() or location.startswith("Nepal") else "Unspecified"
    if location == "Himalaya" or "hindu kush" in location.lower():
        country = "Nepal / regional"
    eco = _match_terms(text, ECOSYSTEM_RULES)
    if not eco:
        eco = ["Unspecified ecosystem"]
    benefits = _match_terms(text, BENEFIT_RULES)
    if not benefits:
        benefits = ["Intended benefit not explicitly stated"]
    variables = VARIABLE_RULES.get(rule["node_id"], []) if rule else []
    populations = POPULATION_RULES.get(rule["node_id"], []) if rule else []
    title = (
        f"{rule['label']} — {location}"
        if rule
        else f"Unclassified climate intervention — {location}"
    )
    if len(text) < 110:
        title = f"{title}: {text}" if rule else title
    assumptions = [
        "The original description is preserved unchanged and remains the authoritative source for this assessment.",
        "The description is a proposal, not a measured intervention; implementation design, scale and management remain unresolved.",
        "Classification is based on the primary objective expressed in the description; supporting works do not define the project category.",
        "Evidence from other regions is treated as a candidate mechanism, not as automatic proof of transferability to this location.",
        "No local hydrological, ecological or socio-economic measurements are supplied by this step.",
        "Generated pathways are candidate hypotheses and must be reviewed against local data and expert judgement.",
    ]
    notes: list[str] = []
    if rule is None:
        notes.append(
            "No supported intervention category matched. The analysis can be saved, but pathway discovery will not start until an intervention type is selected."
        )
    else:
        notes.append(
            f"Primary-objective classification: {rule['label']} "
            f"({round(classification.confidence * 100)}% confidence, weighted term score "
            f"{classification.score:.2f})."
        )
        if classification.basis:
            notes.append("Classification basis: " + "; ".join(classification.basis[:6]) + ".")
        if classification.supporting_activities:
            notes.append(
                "Supporting or secondary activities retained without changing the category: "
                + ", ".join(classification.supporting_activities[:8])
                + "."
            )
        if classification.manual_override:
            notes.append(
                "The explicitly selected category was retained. The description was not silently reclassified."
            )
        if classification.requires_manual_review:
            notes.append(
                "Classification needs manual confirmation because the primary objective is weak or competing categories matched. Pathway discovery is blocked until the category is confirmed."
            )
        for flag in classification.ambiguity_flags:
            if flag not in notes:
                notes.append(flag)
    if req.location is None:
        notes.append("Location was inferred from the description or defaulted to Nepal research mode.")
    if settings.llm_configured:
        notes.append("A provider is configured but local extraction was used for this draft.")
    return AnalysisDraft(
        title=title[:512],
        intervention_type=rule["intervention_type"] if rule else "unclassified",
        matched_intervention_node_id=rule["node_id"] if rule else None,
        intended_benefits=benefits,
        location=location,
        country=country,
        geo_scope=location,
        ecosystems=eco,
        environmental_variables=variables,
        affected_populations=populations,
        time_horizon_years=req.time_horizon_years or 20,
        estimated_budget_npr=_parse_budget(text),
        implementation_duration_years=_parse_duration(text),
        target_population=_parse_target_population(text),
        assumptions=assumptions,
        extraction_mode="deterministic-local",
        confidence=classification.confidence if rule else 0.3,
        notes=notes,
        classification_confidence=classification.confidence if rule else 0.0,
        classification_requires_review=classification.requires_manual_review,
        classification_basis=classification.basis,
        classification_ambiguity_flags=classification.ambiguity_flags,
        supporting_activities=classification.supporting_activities,
        classification_manual_override=classification.manual_override,
        classification_alternatives=classification.alternatives,
        classification_confirmed=not classification.requires_manual_review,
    )


def extract_analysis_draft(req: AnalysisExtractRequest) -> AnalysisDraft:
    """Extract a reviewable draft. The caller must show it to the user first."""
    local = _local_analysis(req)
    if not settings.llm_configured:
        return local
    client = get_llm_client()
    prompt = (
        "Extract a structured intervention draft from the request below. "
        "Classify by the PRIMARY objective of the intervention, not by supporting "
        "activities or isolated keywords (for example, drainage works inside a land "
        "restoration project are supporting activities). The supported intervention_type values are: "
        + ", ".join(rule["intervention_type"] for rule in INTERVENTION_RULES)
        + ". Return the same JSON keys as the schema described by the response format. "
        "Location defaults to Nepal only if no other place is stated. "
        "Keep assumptions explicit and do not invent local measurements.\n\n"
        f"REQUEST:\n{req.intervention_text}\nLOCATION: {req.location or 'not supplied'}\n"
        f"TIME HORIZON: {req.time_horizon_years or 20} years\nOBJECTIVES: {', '.join(req.objectives) or 'not supplied'}\n"
        f"REQUESTED CATEGORY (authoritative if supplied): {req.intervention_type or 'not supplied'}"
    )
    try:
        raw = client.complete_json(
            LLM_ANALYSIS_SYSTEM,
            prompt + "\n\nReturn a single JSON object matching this JSON schema: "
            + json.dumps(LLMAnalysisDraft.model_json_schema()),
        )
        parsed = LLMAnalysisDraft.model_validate(raw)
        matched_rule = next(
            (rule for rule in INTERVENTION_RULES if rule["intervention_type"] == parsed.intervention_type),
            None,
        )
        if matched_rule is None:
            raise LLMValidationError("Provider returned an unsupported intervention type.")
        parsed.title = parsed.title.strip()[:512] or local.title
        parsed.location = parsed.location.strip() or local.location
        parsed.country = parsed.country.strip() or local.country
        parsed.assumptions = parsed.assumptions or local.assumptions
        if "candidate hypotheses" not in " ".join(parsed.assumptions).lower():
            parsed.assumptions.append("Generated pathways are candidate hypotheses and must be verified.")
        notes = list(local.notes)
        if parsed.intervention_type != local.intervention_type:
            notes.append(
                f"Provider proposed '{parsed.intervention_type}', but the primary-objective "
                f"classifier retained '{local.intervention_type}'. The description and manual "
                "category selection are authoritative; review the provider suggestion."
            )
        notes.append("Provider extraction was validated against the PARADOX draft schema.")
        benefits = parsed.intended_benefits or local.intended_benefits
        ecosystems = parsed.ecosystems or local.ecosystems
        variables = (
            parsed.environmental_variables
            or local.environmental_variables
        )
        populations = parsed.affected_populations or local.affected_populations
        return AnalysisDraft(
            title=local.title if parsed.intervention_type != local.intervention_type else parsed.title,
            intervention_type=local.intervention_type,
            matched_intervention_node_id=local.matched_intervention_node_id,
            intended_benefits=benefits,
            location=parsed.location,
            country=parsed.country,
            geo_scope=parsed.location,
            ecosystems=ecosystems,
            environmental_variables=variables,
            affected_populations=populations,
            time_horizon_years=max(1, min(200, parsed.time_horizon_years)),
            estimated_budget_npr=parsed.estimated_budget_npr or local.estimated_budget_npr,
            implementation_duration_years=(
                parsed.implementation_duration_years
                or local.implementation_duration_years
            ),
            target_population=parsed.target_population or local.target_population,
            assumptions=parsed.assumptions,
            extraction_mode="llm-provider",
            confidence=local.classification_confidence,
            notes=notes,
            classification_confidence=local.classification_confidence,
            classification_requires_review=local.classification_requires_review,
            classification_basis=local.classification_basis,
            classification_ambiguity_flags=local.classification_ambiguity_flags,
            supporting_activities=local.supporting_activities,
            classification_manual_override=local.classification_manual_override,
            classification_alternatives=local.classification_alternatives,
            classification_confirmed=local.classification_confirmed,
        )
    except (LLMUnavailable, LLMValidationError, ValidationError, ValueError) as exc:
        logger.warning("LLM analysis extraction failed; staying local: %s", exc)
        local.notes.append("Provider extraction was unavailable or invalid; deterministic local extraction was used.")
        local.extraction_mode = "deterministic-local-fallback"
        return local


def _slug(text: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:56]
    digest = hashlib.sha1(text.lower().encode("utf-8")).hexdigest()[:6]
    return f"auto_{base}_{digest}"


def _normalise_entity(text: str) -> str:
    text = re.sub(r"\s+", " ", text.strip())
    text = re.sub(r"^(the|a|an)\s+", "", text, flags=re.IGNORECASE)
    return text.strip(" ,;:-")[:120]


def _entity_type(label: str) -> str:
    lower = label.lower()
    if any(term in lower for term in ["biodiversity", "species loss", "extinction"]):
        return "outcome"
    if any(term in lower for term in ["flood risk", "water stress", "food insecurity", "vulnerability"]):
        return "outcome"
    if any(term in lower for term in ["watershed", "floodplain", "wetland", "forest ecosystem", "river ecosystem"]):
        return "ecosystem"
    if any(term in lower for term in ["community", "farmer", "resident", "household", "population"]):
        return "population"
    if any(term in lower for term in ["agriculture", "energy sector", "fisheries"]):
        return "sector"
    return "variable"


def _resolve_or_create_node(
    db: Session,
    label: str,
    *,
    preferred_type: str | None = None,
    geo_scope: str = "unstated",
    cache: dict[str, Node] | None = None,
) -> Node:
    clean = _normalise_entity(label)
    cache_key = clean.lower()
    if cache is not None and cache_key in cache:
        return cache[cache_key]
    existing = (
        db.query(Node)
        .filter((Node.label == clean) | (Node.id == _slug(clean)))
        .first()
    )
    if existing:
        if cache is not None:
            cache[cache_key] = existing
        return existing
    # Conservative known-variable lookup by exact alias, never an intervention.
    for node in db.query(Node).filter(Node.node_type != "intervention").all():
        aliases = [alias.lower() for alias in (node.aliases or [])] + [node.label.lower()]
        if clean.lower() in aliases:
            if cache is not None:
                cache[cache_key] = node
            return node
    node_type = preferred_type if preferred_type in {
        "variable",
        "outcome",
        "ecosystem",
        "population",
        "sector",
        "location",
        "mechanism",
    } else _entity_type(clean)
    node = Node(
        id=_slug(clean),
        label=clean,
        node_type=node_type,
        description="Automatically extracted entity. Review and normalise before scientific use.",
        aliases=[clean],
        geo_scope=geo_scope,
        is_adverse=node_type == "outcome",
        node_metadata={"provenance": "automatic_extraction"},
    )
    db.add(node)
    db.flush()
    if cache is not None:
        cache[cache_key] = node
    return node


def _extract_from_sentence(sentence: str) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for pattern, kind in CAUSAL_PATTERNS:
        for match in pattern.finditer(sentence):
            subject = _normalise_entity(match.group("subject"))
            target = _normalise_entity(match.group("object"))
            if (
                len(subject.split()) < 1
                or len(subject.split()) > 14
                or len(target.split()) < 1
                or len(target.split()) > 16
                or subject.lower() in BAD_SUBJECTS
                or target.lower() in BAD_SUBJECTS
                or subject.lower() == target.lower()
            ):
                continue
            if kind == "directional":
                direction = match.group("direction").lower()
                if direction.startswith(("increase", "raise", "enhance", "improve", "promote")):
                    relation_type = "increases"
                    polarity = 1
                elif direction.startswith(("decrease", "reduce", "lower", "decline", "diminish")):
                    relation_type = "decreases"
                    polarity = -1
                else:
                    continue
                evidence_class = "association"
                confidence = 0.48
            elif kind == "causal_verb":
                relation_type = "influences"
                polarity = 1
                evidence_class = "observational_causal"
                confidence = 0.58
            else:
                relation_type = "influences"
                polarity = 1
                evidence_class = "association"
                confidence = 0.42
            hits.append(
                {
                    "subject": subject,
                    "target": target,
                    "relation_type": relation_type,
                    "polarity": polarity,
                    "evidence_class": evidence_class,
                    "confidence": confidence,
                    "sentence": sentence.strip(),
                }
            )
    # Prefer the longest, most specific subject/target pair in a sentence.
    deduped: dict[tuple[str, str, str], dict[str, Any]] = {}
    for hit in hits:
        key = (hit["subject"].lower(), hit["target"].lower(), hit["relation_type"])
        if key not in deduped or len(hit["sentence"]) > len(deduped[key]["sentence"]):
            deduped[key] = hit
    return list(deduped.values())[:6]


def extract_relationships_from_chunks(db: Session, document: Document) -> list[Relationship]:
    """Conservative local extraction with page/sentence provenance."""
    created: list[Relationship] = []
    seen: set[tuple[str, str, str]] = set()
    node_cache: dict[str, Node] = {}
    chunks = (
        db.query(Chunk)
        .filter(Chunk.document_id == document.id)
        .order_by(Chunk.chunk_index)
        .all()
    )
    for chunk in chunks:
        sentences = re.split(r"(?<=[.!?])\s+", chunk.content)
        for sentence in sentences:
            if len(sentence) < 30 or len(sentence) > 1000:
                continue
            for hit in _extract_from_sentence(sentence):
                key = (hit["subject"].lower(), hit["target"].lower(), hit["relation_type"])
                if key in seen:
                    continue
                seen.add(key)
                source = _resolve_or_create_node(
                    db,
                    hit["subject"],
                    geo_scope=document.document_metadata.get("geo_scope", "unstated"),
                    cache=node_cache,
                )
                target = _resolve_or_create_node(
                    db,
                    hit["target"],
                    geo_scope=document.document_metadata.get("geo_scope", "unstated"),
                    cache=node_cache,
                )
                relationship = Relationship(
                    id=f"rel_{uuid.uuid4().hex[:16]}",
                    source_node_id=source.id,
                    target_node_id=target.id,
                    relation_type=hit["relation_type"],
                    polarity=hit["polarity"],
                    description="Automatically extracted directional statement. Not yet expert reviewed.",
                    evidence_class=hit["evidence_class"],
                    evidence_strength="limited",
                    confidence=hit["confidence"],
                    document_id=document.id,
                    chunk_id=chunk.id,
                    page_ref=chunk.page or "unstated",
                    excerpt=hit["sentence"],
                    conditions=[],
                    geo_scope=document.document_metadata.get("geo_scope", "unstated"),
                    temporal_scope="unstated",
                    time_lag_years=None,
                    contradicting_evidence=[],
                    is_inferred=False,
                    is_demo=document.is_demo,
                    relationship_metadata={
                        "extraction_method": "local_causal_sentence_pattern",
                        "review_required": True,
                        "source_sentence": hit["sentence"],
                    },
                )
                db.add(relationship)
                created.append(relationship)
                if len(created) >= 80:
                    return created
    db.flush()
    return created


def extract_relationships_with_llm(
    db: Session,
    document: Document,
    chunk_ids: list[str] | None = None,
    stats: dict[str, int] | None = None,
) -> list[Relationship]:
    """Optional structured extraction. Rejects quotations not present in the chunk.

    Work is bounded two ways so one upload cannot hold the request open for
    minutes: the chunk count is capped and the whole pass stops once the time
    budget is spent. Chunks not attempted are counted in ``stats["skipped"]``.
    """
    if stats is None:
        stats = {}
    stats.setdefault("attempts", 0)
    stats.setdefault("failures", 0)
    stats.setdefault("considered", 0)
    stats.setdefault("skipped", 0)
    if not settings.llm_configured:
        return []
    client = get_llm_client()
    query = db.query(Chunk).filter(Chunk.document_id == document.id)
    if chunk_ids:
        query = query.filter(Chunk.id.in_(chunk_ids))
    created: list[Relationship] = []
    node_cache: dict[str, Node] = {}
    all_chunks = query.order_by(Chunk.chunk_index).all()
    chunk_cap = max(1, settings.llm_extraction_chunks)
    selected = all_chunks[:chunk_cap]
    deadline = time.monotonic() + max(1.0, settings.llm_extraction_budget_seconds)
    for chunk in selected:
        if time.monotonic() >= deadline:
            break
        stats["considered"] += 1
        stats["attempts"] += 1
        prompt = (
            "Extract only explicit relationships from the passage. Each excerpt must be an exact substring "
            "of the passage. Separate association, correlation, causal evidence and mechanism inference. "
            "If the relationship is not supported, omit it. Return JSON with a 'relationships' list, each "
            "with subject, target, relation_type (increases/decreases/influences/transforms), evidence_class, "
            "confidence (0..1), excerpt, conditions, geographic_scope, temporal_scope.\n\n"
            f"PASSAGE ({chunk.page or 'page unknown'}):\n{chunk.content}"
        )
        try:
            raw = client.complete_json(
                LLM_EXTRACTION_SYSTEM,
                prompt + "\n\nJSON schema: " + json.dumps(LLMRelationshipList.model_json_schema()),
            )
            parsed = LLMRelationshipList.model_validate(raw)
        except (LLMUnavailable, LLMValidationError, ValidationError, ValueError) as exc:
            stats["failures"] += 1
            logger.warning("LLM relationship extraction skipped for chunk %s: %s", chunk.id, exc)
            continue
        for item in parsed.relationships:
            if item.excerpt.strip() not in chunk.content:
                logger.warning("Rejected LLM relationship: excerpt not found in source chunk.")
                continue
            source = _resolve_or_create_node(
                db, item.subject, preferred_type=item.subject_type, cache=node_cache
            )
            target = _resolve_or_create_node(
                db, item.target, preferred_type=item.target_type, cache=node_cache
            )
            relation_type = item.relation_type if item.relation_type in {
                "increases",
                "decreases",
                "influences",
                "transforms",
                "depends_on",
                "transfers_risk_to",
            } else "influences"
            polarity = -1 if relation_type == "decreases" else 1
            relationship = Relationship(
                id=f"rel_{uuid.uuid4().hex[:16]}",
                source_node_id=source.id,
                target_node_id=target.id,
                relation_type=relation_type,
                polarity=polarity,
                description="LLM-extracted relationship. Validated against the source excerpt.",
                evidence_class=item.evidence_class,
                evidence_strength="limited",
                confidence=min(0.85, max(0.05, item.confidence)),
                document_id=document.id,
                chunk_id=chunk.id,
                page_ref=chunk.page,
                excerpt=item.excerpt,
                conditions=item.conditions,
                geo_scope=item.geographic_scope,
                temporal_scope=item.temporal_scope,
                time_lag_years=None,
                contradicting_evidence=[],
                is_inferred=item.evidence_class == "mechanism_inference",
                is_demo=document.is_demo,
                relationship_metadata={
                    "extraction_method": "llm_provider",
                    "review_required": True,
                    "excerpt_verified": True,
                },
            )
            db.add(relationship)
            created.append(relationship)
    stats["skipped"] = len(all_chunks) - stats["considered"]
    db.flush()
    return created
