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
import uuid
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

INTERVENTION_RULES: list[dict[str, Any]] = [
    {
        "node_id": "int_afforestation",
        "intervention_type": "afforestation_reforestation",
        "label": "Afforestation / reforestation",
        "patterns": [
            r"\bafforest",
            r"\breforest",
            r"\btree[- ]?plant",
            r"\bplantation",
            r"\bforest restoration",
            r"\bnative forest",
            r"\bcommunity forest",
            r"\bwoodland",
        ],
    },
    {
        "node_id": "int_hydropower",
        "intervention_type": "hydropower",
        "label": "Hydropower development",
        "patterns": [
            r"\bhydropower",
            r"\bhydro[- ]?electric",
            r"\bhydro dam",
            r"\bdams?\b",
            r"\breservoirs?\b",
            r"\brun[- ]of[- ]river",
        ],
    },
    {
        "node_id": "int_flood_embankment",
        "intervention_type": "flood_protection",
        "label": "Flood protection infrastructure",
        "patterns": [
            r"\bembankments?\b",
            r"\blevees?\b",
            r"\bdykes?\b",
            r"\bflood walls?\b",
            r"\bflood protection",
            r"\bflood control",
        ],
    },
    {
        "node_id": "int_agricultural_adaptation",
        "intervention_type": "agricultural_adaptation",
        "label": "Agricultural adaptation",
        "patterns": [
            r"\bconservation agriculture",
            r"\bclimate[- ]smart agriculture",
            r"\bagroforestry",
            r"\bsoil conservation",
            r"\bcrop diversification",
            r"\bwater harvesting",
            r"\birrigation efficiency",
            r"\bagricultural adaptation",
        ],
    },
    {
        "node_id": "int_urban_cooling",
        "intervention_type": "urban_cooling",
        "label": "Urban cooling / green infrastructure",
        "patterns": [
            r"\burban (?:tree|greening|cooling|heat)",
            r"\bgreen (?:roof|infrastructure|space)",
            r"\bshade trees?\b",
            r"\bstreet trees?\b",
            r"\bcool roofs?\b",
            r"\bheat action",
        ],
    },
    {
        "node_id": "int_wetland_restoration",
        "intervention_type": "wetland_restoration",
        "label": "Wetland restoration",
        "patterns": [
            r"\bwetland restoration",
            r"\bwetland rehabilitation",
            r"\bpeatland restoration",
            r"\bmarsh restoration",
            r"\brestore (?:the )?wetland",
            r"\bfloodplain restoration",
        ],
    },
    {
        "node_id": "int_solar_energy",
        "intervention_type": "solar_energy",
        "label": "Utility-scale solar energy",
        "patterns": [
            r"\bsolar (?:farm|park|energy|photovoltaic|pv)",
            r"\bphotovoltaic",
            r"\butility[- ]scale solar",
            r"\brenewable energy infrastructure",
        ],
    },
]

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
    "int_urban_cooling": [
        "Urban temperature",
        "Heat exposure",
        "Urban water demand",
        "Cooling energy demand",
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
}

POPULATION_RULES: dict[str, list[str]] = {
    "int_afforestation": ["Downstream farming households", "Downstream communities"],
    "int_hydropower": ["Downstream communities", "Fishing communities"],
    "int_flood_embankment": ["Downstream communities", "Floodplain residents"],
    "int_agricultural_adaptation": ["Farming households"],
    "int_urban_cooling": ["Urban residents"],
    "int_wetland_restoration": ["Wetland-dependent households", "Fishing communities"],
    "int_solar_energy": ["Land-dependent communities", "Local ecosystems"],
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
    assumptions: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0, le=1)
    notes: list[str] = Field(default_factory=list)


def _match_intervention(text: str) -> tuple[dict[str, Any] | None, float]:
    lower = text.lower()
    best: tuple[dict[str, Any] | None, float] = (None, 0.0)
    for rule in INTERVENTION_RULES:
        hits = sum(1 for pattern in rule["patterns"] if re.search(pattern, lower, re.IGNORECASE))
        if hits:
            score = min(1.0, 0.55 + 0.18 * hits)
            if score > best[1]:
                best = (rule, score)
    return best


def _match_terms(text: str, rules: list[tuple[str, str]]) -> list[str]:
    lower = text.lower()
    found = []
    for pattern, label in rules:
        if re.search(pattern, lower, re.IGNORECASE) and label not in found:
            found.append(label)
    return found


def _detect_location(text: str) -> str:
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
            return term
    return "Nepal (default research mode)"


def _local_analysis(req: AnalysisExtractRequest) -> AnalysisDraft:
    text = req.intervention_text.strip()
    rule, match_confidence = _match_intervention(text)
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
        "The description is a proposal, not a measured intervention; implementation design, scale and management remain unresolved.",
        "Evidence from other regions is treated as a candidate mechanism, not as automatic proof of transferability to this location.",
        "No local hydrological, ecological or socio-economic measurements are supplied by this step.",
        "Generated pathways are candidate hypotheses and must be reviewed against local data and expert judgement.",
    ]
    notes: list[str] = []
    if rule is None:
        notes.append(
            "No supported intervention category matched. The analysis can be saved, but pathway discovery will not start until an intervention type is selected."
        )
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
        assumptions=assumptions,
        extraction_mode="deterministic-local",
        confidence=match_confidence if rule else 0.3,
        notes=notes,
    )


def extract_analysis_draft(req: AnalysisExtractRequest) -> AnalysisDraft:
    """Extract a reviewable draft. The caller must show it to the user first."""
    local = _local_analysis(req)
    if not settings.llm_configured:
        return local
    client = get_llm_client()
    prompt = (
        "Extract a structured intervention draft from the request below. "
        "The supported intervention_type values are: "
        + ", ".join(rule["intervention_type"] for rule in INTERVENTION_RULES)
        + ". Return the same JSON keys as the schema described by the response format. "
        "Location defaults to Nepal only if no other place is stated. "
        "Keep assumptions explicit and do not invent local measurements.\n\n"
        f"REQUEST:\n{req.intervention_text}\nLOCATION: {req.location or 'not supplied'}\n"
        f"TIME HORIZON: {req.time_horizon_years or 20} years\nOBJECTIVES: {', '.join(req.objectives) or 'not supplied'}"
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
        return AnalysisDraft(
            title=parsed.title,
            intervention_type=parsed.intervention_type,
            matched_intervention_node_id=matched_rule["node_id"],
            intended_benefits=parsed.intended_benefits,
            location=parsed.location,
            country=parsed.country,
            geo_scope=parsed.location,
            ecosystems=parsed.ecosystems,
            environmental_variables=parsed.environmental_variables or VARIABLE_RULES.get(matched_rule["node_id"], []),
            affected_populations=parsed.affected_populations,
            time_horizon_years=max(1, min(200, parsed.time_horizon_years)),
            assumptions=parsed.assumptions,
            extraction_mode="llm-provider",
            confidence=parsed.confidence,
            notes=parsed.notes + ["LLM output validated against the PARADOX draft schema."],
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
) -> Node:
    clean = _normalise_entity(label)
    existing = (
        db.query(Node)
        .filter((Node.label == clean) | (Node.id == _slug(clean)))
        .first()
    )
    if existing:
        return existing
    # Conservative known-variable lookup by exact alias, never an intervention.
    for node in db.query(Node).filter(Node.node_type != "intervention").all():
        aliases = [alias.lower() for alias in (node.aliases or [])] + [node.label.lower()]
        if clean.lower() in aliases:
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
                )
                target = _resolve_or_create_node(
                    db,
                    hit["target"],
                    geo_scope=document.document_metadata.get("geo_scope", "unstated"),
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
    """Optional structured extraction. Rejects quotations not present in the chunk."""
    if stats is None:
        stats = {}
    stats.setdefault("attempts", 0)
    stats.setdefault("failures", 0)
    if not settings.llm_configured:
        return []
    client = get_llm_client()
    query = db.query(Chunk).filter(Chunk.document_id == document.id)
    if chunk_ids:
        query = query.filter(Chunk.id.in_(chunk_ids))
    created: list[Relationship] = []
    for chunk in query.order_by(Chunk.chunk_index).limit(20).all():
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
            source = _resolve_or_create_node(db, item.subject, preferred_type=item.subject_type)
            target = _resolve_or_create_node(db, item.target, preferred_type=item.target_type)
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
    db.flush()
    return created
