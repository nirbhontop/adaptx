"""Transparent Monte Carlo scenario engine for ADAPT-X.

The engine is intentionally simple and auditable: triangular distributions for
bounded uncertain parameters, independent draws, seeded reproducibility. All
parameter ranges are DEMO ESTIMATES assembled for pathway exploration. They are
not calibrated to a specific site and must be replaced with local measurements
before any decision use.

Alternative profiles are grouped by intervention family so a flood assessment
is compared with flood options, not forest options.
"""
from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

import numpy as np
from sqlalchemy.orm import Session

from ..models import Analysis, ResearchRun, ScenarioRun
from ..schemas import (
    CorrelationPair,
    HistogramBin,
    IndicatorResult,
    ScenarioResponse,
    SensitivityItem,
    SimulationOptions,
)

# ---------------------------------------------------------------------------
# Alternative profiles
# ---------------------------------------------------------------------------

ALTERNATIVES: dict[str, dict[str, Any]] = {
    # Forest and watershed restoration
    "monoculture_plantation": {
        "label": "Monoculture plantation",
        "description": "Fast-growing single-species plantation targeted at timber and carbon.",
        "category": "forest",
        "parameters": {
            "carbon_rate_tc_ha_yr": (2.4, 1.6, 3.4),
            "flow_change_pct": (-30.0, -50.0, -15.0),
            "flood_reduction_pct": (6.0, 0.0, 14.0),
            "soil_retention_pct": (15.0, 2.0, 30.0),
            "biodiversity_delta": (-10.0, -22.0, 2.0),
            "cost_index": (35.0, 22.0, 55.0),
        },
        "caveats": [
            "Water-yield reduction is the largest among alternatives in this demo framing.",
            "Biodiversity and soil outcomes depend strongly on species and rotation length.",
        ],
    },
    "native_restoration": {
        "label": "Native forest restoration",
        "description": "Mixed native species restoration of degraded forest land.",
        "category": "forest",
        "parameters": {
            "carbon_rate_tc_ha_yr": (1.8, 0.9, 3.2),
            "flow_change_pct": (-18.0, -35.0, -8.0),
            "flood_reduction_pct": (12.0, 2.0, 24.0),
            "soil_retention_pct": (35.0, 15.0, 55.0),
            "biodiversity_delta": (22.0, 8.0, 38.0),
            "cost_index": (55.0, 38.0, 78.0),
        },
        "caveats": [
            "Carbon accrual is slower than monoculture but more persistent in this framing.",
            "Dry-season flow effects remain contested; local hydrological measurement is required.",
        ],
    },
    "assisted_regeneration": {
        "label": "Assisted natural regeneration",
        "description": "Protection and light silvicultural treatment of existing regeneration.",
        "category": "forest",
        "parameters": {
            "carbon_rate_tc_ha_yr": (1.0, 0.4, 2.1),
            "flow_change_pct": (-8.0, -20.0, -2.0),
            "flood_reduction_pct": (10.0, 2.0, 20.0),
            "soil_retention_pct": (30.0, 12.0, 50.0),
            "biodiversity_delta": (18.0, 6.0, 32.0),
            "cost_index": (25.0, 12.0, 42.0),
        },
        "caveats": [
            "Outcomes depend on existing regeneration density, grazing control and fire management.",
            "Lowest cost assumption is a demo estimate, not a budget.",
        ],
    },
    "watershed_restoration": {
        "label": "Integrated watershed restoration",
        "description": "Combination of reforestation, gully treatment, terracing and water harvesting.",
        "category": "forest",
        "parameters": {
            "carbon_rate_tc_ha_yr": (1.2, 0.5, 2.4),
            "flow_change_pct": (-12.0, -28.0, -3.0),
            "flood_reduction_pct": (28.0, 12.0, 45.0),
            "soil_retention_pct": (45.0, 25.0, 68.0),
            "biodiversity_delta": (15.0, 4.0, 30.0),
            "cost_index": (70.0, 50.0, 92.0),
        },
        "caveats": [
            "Flood reduction benefits are highly scale- and design-dependent.",
            "Highest implementation cost in this demo framing.",
        ],
    },
    # Flood protection
    "embankment_reinforcement": {
        "label": "Embankment reinforcement",
        "description": "Reinforced and extended river embankments protecting a floodplain reach.",
        "category": "flood",
        "parameters": {
            "flood_reduction_pct": (45.0, 30.0, 65.0),
            "exposure_reduction_pct": (55.0, 35.0, 75.0),
            "risk_transfer_index": (70.0, 45.0, 90.0),
            "connectivity_delta": (-35.0, -55.0, -15.0),
            "habitat_delta": (-30.0, -50.0, -10.0),
            "cost_index": (58.0, 42.0, 78.0),
        },
        "caveats": [
            "Local protection can transfer flood risk downstream.",
            "Performance depends on maintenance and sediment management.",
        ],
    },
    "floodplain_restoration": {
        "label": "Floodplain restoration",
        "description": "Reconnect floodplain storage and restore buffering vegetation.",
        "category": "flood",
        "parameters": {
            "flood_reduction_pct": (28.0, 12.0, 45.0),
            "exposure_reduction_pct": (30.0, 15.0, 48.0),
            "risk_transfer_index": (18.0, 6.0, 35.0),
            "connectivity_delta": (35.0, 15.0, 55.0),
            "habitat_delta": (32.0, 12.0, 52.0),
            "cost_index": (62.0, 45.0, 82.0),
        },
        "caveats": [
            "Requires available floodplain land and land-use agreements.",
            "Protection level is lower than hard infrastructure in this framing.",
        ],
    },
    "upstream_watershed": {
        "label": "Upstream watershed treatment",
        "description": "Gully treatment, terracing and revegetation in the upper catchment.",
        "category": "flood",
        "parameters": {
            "flood_reduction_pct": (35.0, 18.0, 55.0),
            "exposure_reduction_pct": (32.0, 15.0, 50.0),
            "risk_transfer_index": (20.0, 8.0, 38.0),
            "connectivity_delta": (22.0, 8.0, 40.0),
            "habitat_delta": (26.0, 10.0, 45.0),
            "cost_index": (72.0, 55.0, 92.0),
        },
        "caveats": [
            "Benefits accumulate slowly and depend on catchment-wide participation.",
            "Extreme events may overwhelm distributed measures.",
        ],
    },
    "early_warning_system": {
        "label": "Community early-warning system",
        "description": "Monitoring, forecasts and community response rather than structural protection.",
        "category": "flood",
        "parameters": {
            "flood_reduction_pct": (8.0, 2.0, 18.0),
            "exposure_reduction_pct": (38.0, 22.0, 58.0),
            "risk_transfer_index": (8.0, 2.0, 18.0),
            "connectivity_delta": (2.0, -5.0, 8.0),
            "habitat_delta": (0.0, -5.0, 5.0),
            "cost_index": (18.0, 10.0, 30.0),
        },
        "caveats": [
            "Reduces exposure and losses but not the physical flood peak.",
            "Depends on sustained forecasting capacity and trust.",
        ],
    },
    # Urban drainage and cooling
    "grey_drainage": {
        "label": "Concrete drainage upgrade",
        "description": "Engineered channels and pipes to move stormwater out of the city quickly.",
        "category": "urban",
        "parameters": {
            "runoff_reduction_pct": (20.0, 10.0, 32.0),
            "peak_discharge_reduction_pct": (35.0, 22.0, 50.0),
            "heat_reduction_c": (2.0, -2.0, 6.0),
            "green_space_delta_pct": (-12.0, -22.0, -3.0),
            "water_quality_delta": (-18.0, -32.0, -6.0),
            "cost_index": (55.0, 40.0, 72.0),
        },
        "caveats": [
            "Fast conveyance can increase downstream peak discharge.",
            "Limited co-benefits for heat, habitat or water quality.",
        ],
    },
    "green_infrastructure": {
        "label": "Distributed green infrastructure",
        "description": "Street trees, rain gardens, permeable surfaces and retention cells.",
        "category": "urban",
        "parameters": {
            "runoff_reduction_pct": (28.0, 15.0, 42.0),
            "peak_discharge_reduction_pct": (18.0, 8.0, 30.0),
            "heat_reduction_c": (18.0, 8.0, 30.0),
            "green_space_delta_pct": (30.0, 15.0, 48.0),
            "water_quality_delta": (12.0, 2.0, 24.0),
            "cost_index": (48.0, 32.0, 66.0),
        },
        "caveats": [
            "Land availability and maintenance determine performance.",
            "Small storm events are managed better than extreme events.",
        ],
    },
    "blue_green_corridor": {
        "label": "Blue-green corridor",
        "description": "Connected river, canal, wetland and park corridor through the urban area.",
        "category": "urban",
        "parameters": {
            "runoff_reduction_pct": (35.0, 20.0, 52.0),
            "peak_discharge_reduction_pct": (30.0, 16.0, 46.0),
            "heat_reduction_c": (22.0, 10.0, 36.0),
            "green_space_delta_pct": (40.0, 22.0, 60.0),
            "water_quality_delta": (20.0, 8.0, 34.0),
            "cost_index": (68.0, 50.0, 88.0),
        },
        "caveats": [
            "Highest co-benefit profile but also high land and capital demand.",
            "Requires coordinated land acquisition and long-term governance.",
        ],
    },
    "permeable_retrofit": {
        "label": "Permeable-surface retrofit",
        "description": "Retrofit pavements, courtyards and parking areas with permeable surfaces.",
        "category": "urban",
        "parameters": {
            "runoff_reduction_pct": (22.0, 12.0, 34.0),
            "peak_discharge_reduction_pct": (16.0, 6.0, 28.0),
            "heat_reduction_c": (6.0, 0.0, 14.0),
            "green_space_delta_pct": (12.0, 4.0, 22.0),
            "water_quality_delta": (8.0, 0.0, 18.0),
            "cost_index": (30.0, 18.0, 44.0),
        },
        "caveats": [
            "Cheap per site but limited without catchment-wide coverage.",
            "Clogging and maintenance reduce performance over time.",
        ],
    },
    # Himalayan road development
    "standard_cut_fill": {
        "label": "Standard cut-and-fill road",
        "description": "Conventional hill-road construction with cut slopes and side casting.",
        "category": "roads",
        "parameters": {
            "market_access_gain_pct": (45.0, 30.0, 60.0),
            "landslide_risk_delta": (28.0, 12.0, 48.0),
            "sediment_yield_change_pct": (35.0, 18.0, 55.0),
            "habitat_fragmentation_delta": (30.0, 15.0, 48.0),
            "connectivity_gain_index": (55.0, 35.0, 72.0),
            "cost_index": (40.0, 28.0, 55.0),
        },
        "caveats": [
            "Cheapest capital profile but highest slope and sediment exposure.",
            "Road-cut spoil can destabilise slopes during monsoon rainfall.",
        ],
    },
    "bioengineering_stabilized": {
        "label": "Bioengineered road alignment",
        "description": "Road with vegetative slope protection, drainage and controlled spoil disposal.",
        "category": "roads",
        "parameters": {
            "market_access_gain_pct": (38.0, 24.0, 52.0),
            "landslide_risk_delta": (12.0, 2.0, 24.0),
            "sediment_yield_change_pct": (18.0, 6.0, 32.0),
            "habitat_fragmentation_delta": (22.0, 8.0, 38.0),
            "connectivity_gain_index": (48.0, 30.0, 66.0),
            "cost_index": (58.0, 42.0, 74.0),
        },
        "caveats": [
            "Slope stability depends on planting survival and drainage maintenance.",
            "Moderate capital premium over conventional construction.",
        ],
    },
    "tunnel_alignment": {
        "label": "Tunnel-heavy alignment",
        "description": "Long tunnels and bridged sections that avoid unstable surface slopes.",
        "category": "roads",
        "parameters": {
            "market_access_gain_pct": (52.0, 35.0, 68.0),
            "landslide_risk_delta": (8.0, 0.0, 18.0),
            "sediment_yield_change_pct": (10.0, 2.0, 22.0),
            "habitat_fragmentation_delta": (14.0, 4.0, 26.0),
            "connectivity_gain_index": (62.0, 42.0, 80.0),
            "cost_index": (82.0, 65.0, 95.0),
        },
        "caveats": [
            "Lowest surface disturbance but highest capital cost.",
            "Tunnel drainage and construction waste still require management.",
        ],
    },
    "gravel_upgrade": {
        "label": "Gravel road upgrade",
        "description": "Low-cost improvement of an existing rural track with drainage works.",
        "category": "roads",
        "parameters": {
            "market_access_gain_pct": (28.0, 16.0, 42.0),
            "landslide_risk_delta": (20.0, 8.0, 36.0),
            "sediment_yield_change_pct": (25.0, 12.0, 42.0),
            "habitat_fragmentation_delta": (18.0, 6.0, 32.0),
            "connectivity_gain_index": (40.0, 25.0, 56.0),
            "cost_index": (24.0, 14.0, 36.0),
        },
        "caveats": [
            "Lower cost and disturbance but weaker all-weather reliability.",
            "Drainage quality drives long-term slope performance.",
        ],
    },
    # Hydropower
    "run_of_river": {
        "label": "Run-of-river scheme",
        "description": "Diverted flow through turbines with limited storage.",
        "category": "hydro",
        "parameters": {
            "firm_generation_index": (55.0, 40.0, 70.0),
            "dry_flow_change_pct": (-10.0, -22.0, -2.0),
            "sediment_trapping_pct": (15.0, 5.0, 28.0),
            "fish_connectivity_delta": (-25.0, -45.0, -8.0),
            "methane_index": (18.0, 8.0, 30.0),
            "cost_index": (52.0, 38.0, 68.0),
        },
        "caveats": [
            "Diverted reaches can lose dry-season flow and connectivity.",
            "Sediment management is critical in Himalayan rivers.",
        ],
    },
    "peaking_storage": {
        "label": "Peaking storage scheme",
        "description": "Reservoir storage used to shift generation toward peak demand.",
        "category": "hydro",
        "parameters": {
            "firm_generation_index": (75.0, 60.0, 88.0),
            "dry_flow_change_pct": (-18.0, -35.0, -5.0),
            "sediment_trapping_pct": (55.0, 38.0, 72.0),
            "fish_connectivity_delta": (-55.0, -75.0, -30.0),
            "methane_index": (48.0, 30.0, 66.0),
            "cost_index": (78.0, 62.0, 92.0),
        },
        "caveats": [
            "Highest firm-capacity profile but largest river-system footprint.",
            "Reservoir methane and sediment trapping carry long-lived effects.",
        ],
    },
    "sediment_management": {
        "label": "Sediment-managed cascade",
        "description": "Run-of-river cascade with flushing and sediment bypass.",
        "category": "hydro",
        "parameters": {
            "firm_generation_index": (58.0, 42.0, 72.0),
            "dry_flow_change_pct": (-12.0, -25.0, -3.0),
            "sediment_trapping_pct": (18.0, 6.0, 32.0),
            "fish_connectivity_delta": (-18.0, -32.0, -6.0),
            "methane_index": (20.0, 8.0, 34.0),
            "cost_index": (66.0, 50.0, 82.0),
        },
        "caveats": [
            "Sediment bypass reduces trapping but adds operating complexity.",
            "Local sediment data are required to calibrate performance.",
        ],
    },
    "environmental_flow_cascade": {
        "label": "Environmental-flow cascade",
        "description": "Cascade designed around minimum environmental flows and fish passage.",
        "category": "hydro",
        "parameters": {
            "firm_generation_index": (48.0, 34.0, 62.0),
            "dry_flow_change_pct": (-6.0, -15.0, 2.0),
            "sediment_trapping_pct": (30.0, 16.0, 46.0),
            "fish_connectivity_delta": (-12.0, -25.0, -3.0),
            "methane_index": (30.0, 16.0, 46.0),
            "cost_index": (68.0, 52.0, 84.0),
        },
        "caveats": [
            "Lower generation but better river-system performance in this framing.",
            "Ecological outcomes require monitoring and adaptive operation.",
        ],
    },
    # Agriculture
    "climate_smart_agriculture": {
        "label": "Climate-smart agriculture",
        "description": "Conservation agriculture, agroforestry and water harvesting on farmland.",
        "category": "agriculture",
        "parameters": {
            "soil_carbon_gain_tc_ha": (12.0, 4.0, 24.0),
            "yield_gain_pct": (18.0, 6.0, 32.0),
            "water_use_change_pct": (-12.0, -25.0, -2.0),
            "income_gain_pct": (20.0, 8.0, 34.0),
            "adoption_index": (62.0, 40.0, 80.0),
            "cost_index": (38.0, 24.0, 54.0),
        },
        "caveats": [
            "Farm-level adoption and extension capacity drive most of the uncertainty.",
            "Carbon effects are small per hectare but may be widespread.",
        ],
    },
    "agroforestry": {
        "label": "Farm agroforestry",
        "description": "Trees integrated into fields and boundaries for multiple benefits.",
        "category": "agriculture",
        "parameters": {
            "soil_carbon_gain_tc_ha": (20.0, 8.0, 36.0),
            "yield_gain_pct": (12.0, 2.0, 24.0),
            "water_use_change_pct": (-8.0, -18.0, 2.0),
            "income_gain_pct": (16.0, 4.0, 30.0),
            "adoption_index": (52.0, 32.0, 72.0),
            "cost_index": (44.0, 30.0, 60.0),
        },
        "caveats": [
            "Tree-crop competition can offset yield gains.",
            "Long establishment period before mature benefits.",
        ],
    },
    "conservation_agriculture": {
        "label": "Conservation agriculture",
        "description": "Minimum tillage, residue retention and diversified rotations.",
        "category": "agriculture",
        "parameters": {
            "soil_carbon_gain_tc_ha": (15.0, 6.0, 28.0),
            "yield_gain_pct": (10.0, 2.0, 20.0),
            "water_use_change_pct": (-15.0, -28.0, -4.0),
            "income_gain_pct": (10.0, 2.0, 22.0),
            "adoption_index": (58.0, 38.0, 76.0),
            "cost_index": (24.0, 14.0, 38.0),
        },
        "caveats": [
            "Residue retention competes with livestock fodder use.",
            "Benefits build over several seasons.",
        ],
    },
    "irrigation_efficiency": {
        "label": "Irrigation efficiency upgrade",
        "description": "Canal lining, scheduling and on-farm water application improvements.",
        "category": "agriculture",
        "parameters": {
            "soil_carbon_gain_tc_ha": (4.0, 0.0, 10.0),
            "yield_gain_pct": (14.0, 4.0, 26.0),
            "water_use_change_pct": (-24.0, -40.0, -10.0),
            "income_gain_pct": (12.0, 4.0, 24.0),
            "adoption_index": (46.0, 28.0, 64.0),
            "cost_index": (48.0, 34.0, 64.0),
        },
        "caveats": [
            "Water savings can be captured by expanded irrigated area.",
            "Canal-lining can reduce groundwater recharge.",
        ],
    },
    # Wetlands
    "wetland_restoration": {
        "label": "Wetland restoration",
        "description": "Rehabilitate degraded wetland hydrology, vegetation and habitat.",
        "category": "wetland",
        "parameters": {
            "flood_reduction_pct": (25.0, 12.0, 40.0),
            "carbon_gain_tc_ha_yr": (3.0, 1.2, 5.5),
            "methane_index": (45.0, 25.0, 70.0),
            "water_quality_delta": (28.0, 12.0, 45.0),
            "biodiversity_delta": (30.0, 14.0, 48.0),
            "cost_index": (42.0, 28.0, 58.0),
        },
        "caveats": [
            "Wetlands can be methane sources even while providing other benefits.",
            "Restoration success depends on hydrology and tenure.",
        ],
    },
    "floodplain_reconnection": {
        "label": "Floodplain reconnection",
        "description": "Remove barriers and restore seasonal floodplain inundation.",
        "category": "wetland",
        "parameters": {
            "flood_reduction_pct": (38.0, 20.0, 58.0),
            "carbon_gain_tc_ha_yr": (2.0, 0.6, 4.0),
            "methane_index": (35.0, 18.0, 56.0),
            "water_quality_delta": (20.0, 8.0, 36.0),
            "biodiversity_delta": (35.0, 18.0, 55.0),
            "cost_index": (36.0, 22.0, 52.0),
        },
        "caveats": [
            "Requires land-use agreements and may affect existing uses.",
            "Flood storage benefits depend on connectivity and timing.",
        ],
    },
    "constructed_wetland": {
        "label": "Constructed treatment wetland",
        "description": "Engineered wetland for water treatment, storage and habitat.",
        "category": "wetland",
        "parameters": {
            "flood_reduction_pct": (18.0, 6.0, 32.0),
            "carbon_gain_tc_ha_yr": (1.0, 0.2, 2.4),
            "methane_index": (28.0, 12.0, 48.0),
            "water_quality_delta": (40.0, 24.0, 58.0),
            "biodiversity_delta": (18.0, 6.0, 32.0),
            "cost_index": (55.0, 40.0, 72.0),
        },
        "caveats": [
            "Treatment performance varies seasonally.",
            "Requires land, lining and long-term operation.",
        ],
    },
    # Solar
    "utility_solar": {
        "label": "Utility-scale solar",
        "description": "Ground-mounted solar array on dedicated land.",
        "category": "solar",
        "parameters": {
            "generation_index": (70.0, 55.0, 84.0),
            "land_use_change_pct": (55.0, 38.0, 72.0),
            "habitat_delta": (-25.0, -45.0, -8.0),
            "carbon_benefit_tc_ha": (38.0, 22.0, 58.0),
            "energy_access_gain": (62.0, 44.0, 78.0),
            "cost_index": (46.0, 32.0, 62.0),
        },
        "caveats": [
            "Land-use change can offset carbon and habitat benefits.",
            "Grid connection and storage determine usable output.",
        ],
    },
    "agrivoltaics": {
        "label": "Agrivoltaic solar",
        "description": "Solar generation integrated with crop or pasture production.",
        "category": "solar",
        "parameters": {
            "generation_index": (52.0, 38.0, 66.0),
            "land_use_change_pct": (28.0, 15.0, 42.0),
            "habitat_delta": (-8.0, -18.0, 4.0),
            "carbon_benefit_tc_ha": (26.0, 14.0, 40.0),
            "energy_access_gain": (54.0, 36.0, 70.0),
            "cost_index": (58.0, 42.0, 74.0),
        },
        "caveats": [
            "Crop yields under panels depend on species and spacing.",
            "Higher balance-of-system cost.",
        ],
    },
    "rooftop_solar": {
        "label": "Rooftop solar programme",
        "description": "Distributed rooftop generation without new land conversion.",
        "category": "solar",
        "parameters": {
            "generation_index": (38.0, 26.0, 52.0),
            "land_use_change_pct": (2.0, 0.0, 8.0),
            "habitat_delta": (0.0, -3.0, 3.0),
            "carbon_benefit_tc_ha": (12.0, 6.0, 22.0),
            "energy_access_gain": (34.0, 20.0, 50.0),
            "cost_index": (40.0, 26.0, 56.0),
        },
        "caveats": [
            "Land sparing but limited by roof stock and grid capacity.",
            "Distribution and storage are the main constraints.",
        ],
    },
    # Land and soil restoration
    "restoration_native": {
        "label": "Native ecosystem restoration",
        "description": "Native species re-establishment with soil protection, monitoring and assisted recovery.",
        "category": "restoration",
        "parameters": {
            "carbon_rate_tc_ha_yr": (1.3, 0.6, 2.4),
            "soil_retention_pct": (45.0, 25.0, 65.0),
            "contaminant_reduction_pct": (40.0, 20.0, 65.0),
            "vegetation_cover_pct": (35.0, 20.0, 55.0),
            "biodiversity_delta": (20.0, 8.0, 34.0),
            "cost_index": (55.0, 38.0, 75.0),
        },
        "caveats": [
            "Recovery time depends on soil condition, seed source and grazing control.",
            "Contaminant reduction is a screening proxy, not a measured cleanup standard.",
        ],
    },
    "phytoremediation_cover": {
        "label": "Phytoremediation and cover",
        "description": "Contaminant-tolerant vegetation, mulch and monitoring to stabilise and progressively remove pollutants.",
        "category": "restoration",
        "parameters": {
            "carbon_rate_tc_ha_yr": (0.8, 0.3, 1.8),
            "soil_retention_pct": (35.0, 15.0, 55.0),
            "contaminant_reduction_pct": (55.0, 35.0, 75.0),
            "vegetation_cover_pct": (25.0, 12.0, 42.0),
            "biodiversity_delta": (12.0, 3.0, 24.0),
            "cost_index": (42.0, 28.0, 60.0),
        },
        "caveats": [
            "Phytoremediation is slower than excavation and depends on contaminant chemistry.",
            "Residue management and long-term monitoring are required.",
        ],
    },
    "soil_amendment_cap": {
        "label": "Soil amendment and containment",
        "description": "Engineered cover, soil amendments and containment to reduce exposure while treatment proceeds.",
        "category": "restoration",
        "parameters": {
            "carbon_rate_tc_ha_yr": (0.5, 0.2, 1.2),
            "soil_retention_pct": (30.0, 15.0, 50.0),
            "contaminant_reduction_pct": (65.0, 45.0, 85.0),
            "vegetation_cover_pct": (15.0, 5.0, 30.0),
            "biodiversity_delta": (5.0, -2.0, 15.0),
            "cost_index": (65.0, 48.0, 85.0),
        },
        "caveats": [
            "Containment reduces exposure but may leave contamination in place.",
            "Long-term monitoring and cover maintenance are essential.",
        ],
    },
    "regenerative_land_use": {
        "label": "Regenerative land use",
        "description": "Restoration combined with regenerative cropping, agroforestry and local livelihood use.",
        "category": "restoration",
        "parameters": {
            "carbon_rate_tc_ha_yr": (1.5, 0.7, 2.8),
            "soil_retention_pct": (40.0, 22.0, 60.0),
            "contaminant_reduction_pct": (30.0, 15.0, 50.0),
            "vegetation_cover_pct": (30.0, 18.0, 48.0),
            "biodiversity_delta": (15.0, 5.0, 28.0),
            "cost_index": (38.0, 24.0, 55.0),
        },
        "caveats": [
            "Food or fodder production requires contaminant testing before use.",
            "Benefits depend on tenure, extension support and market access.",
        ],
    },
    # Wastewater treatment
    "centralized_treatment": {
        "label": "Centralised treatment plant",
        "description": "Conventional collection and treatment plant with sludge handling.",
        "category": "wastewater",
        "parameters": {
            "pollutant_reduction_pct": (75.0, 58.0, 90.0),
            "reliability_index": (72.0, 52.0, 88.0),
            "water_quality_delta": (28.0, 12.0, 42.0),
            "exposure_reduction_pct": (42.0, 24.0, 60.0),
            "energy_index": (58.0, 42.0, 76.0),
            "cost_index": (68.0, 48.0, 88.0),
        },
        "caveats": [
            "Performance depends on continuous power, operation and maintenance.",
            "Centralised collection can be expensive in dispersed settlements.",
        ],
    },
    "decentralized_wetlands": {
        "label": "Decentralised constructed wetlands",
        "description": "Distributed treatment wetlands and settling systems for local wastewater.",
        "category": "wastewater",
        "parameters": {
            "pollutant_reduction_pct": (55.0, 35.0, 75.0),
            "reliability_index": (60.0, 42.0, 78.0),
            "water_quality_delta": (20.0, 8.0, 34.0),
            "exposure_reduction_pct": (30.0, 15.0, 48.0),
            "energy_index": (22.0, 12.0, 36.0),
            "cost_index": (38.0, 24.0, 55.0),
        },
        "caveats": [
            "Land area and climate affect treatment performance.",
            "Nutrient and pathogen removal is lower than conventional plants.",
        ],
    },
    "industrial_pretreatment": {
        "label": "Industrial pre-treatment",
        "description": "Source control and pre-treatment of industrial effluent before discharge.",
        "category": "wastewater",
        "parameters": {
            "pollutant_reduction_pct": (68.0, 48.0, 85.0),
            "reliability_index": (65.0, 46.0, 82.0),
            "water_quality_delta": (24.0, 10.0, 38.0),
            "exposure_reduction_pct": (36.0, 18.0, 54.0),
            "energy_index": (46.0, 32.0, 64.0),
            "cost_index": (52.0, 36.0, 70.0),
        },
        "caveats": [
            "Requires enforceable discharge standards and industrial compliance.",
            "Does not treat domestic wastewater.",
        ],
    },
    "reuse_recycling": {
        "label": "Treatment and reuse",
        "description": "Treatment plus safe reuse of water and recovered nutrients.",
        "category": "wastewater",
        "parameters": {
            "pollutant_reduction_pct": (62.0, 44.0, 80.0),
            "reliability_index": (58.0, 40.0, 76.0),
            "water_quality_delta": (22.0, 9.0, 36.0),
            "exposure_reduction_pct": (34.0, 17.0, 52.0),
            "energy_index": (40.0, 26.0, 58.0),
            "cost_index": (44.0, 30.0, 62.0),
        },
        "caveats": [
            "Reuse requires water-quality safeguards and user acceptance.",
            "Recovered nutrients need contaminant testing before land application.",
        ],
    },
}

DEFAULT_ALTERNATIVE = "native_restoration"

CATEGORY_LABELS = {
    "forest": "Forest and watershed restoration",
    "flood": "Flood protection",
    "urban": "Urban drainage and cooling",
    "roads": "Road infrastructure",
    "hydro": "Hydropower",
    "agriculture": "Agricultural adaptation",
    "wetland": "Wetland restoration",
    "solar": "Solar energy",
    "restoration": "Land and soil restoration",
    "wastewater": "Wastewater treatment",
    "unclassified": "Unclassified / needs review",
}

ALTERNATIVE_GROUPS: dict[str, list[str]] = {
    "forest": [
        "monoculture_plantation",
        "native_restoration",
        "assisted_regeneration",
        "watershed_restoration",
    ],
    "flood": [
        "embankment_reinforcement",
        "floodplain_restoration",
        "upstream_watershed",
        "early_warning_system",
    ],
    "urban": [
        "grey_drainage",
        "green_infrastructure",
        "blue_green_corridor",
        "permeable_retrofit",
    ],
    "roads": [
        "standard_cut_fill",
        "bioengineering_stabilized",
        "tunnel_alignment",
        "gravel_upgrade",
    ],
    "hydro": [
        "run_of_river",
        "peaking_storage",
        "sediment_management",
        "environmental_flow_cascade",
    ],
    "agriculture": [
        "climate_smart_agriculture",
        "agroforestry",
        "conservation_agriculture",
        "irrigation_efficiency",
    ],
    "wetland": [
        "wetland_restoration",
        "floodplain_reconnection",
        "constructed_wetland",
    ],
    "solar": ["utility_solar", "agrivoltaics", "rooftop_solar"],
    "restoration": [
        "restoration_native",
        "phytoremediation_cover",
        "soil_amendment_cap",
        "regenerative_land_use",
    ],
    "wastewater": [
        "centralized_treatment",
        "decentralized_wetlands",
        "industrial_pretreatment",
        "reuse_recycling",
    ],
}

INTERVENTION_CATEGORY = {
    "afforestation_reforestation": "forest",
    "forest_restoration": "forest",
    "hydropower": "hydro",
    "flood_protection": "flood",
    "flood_adaptation": "flood",
    "urban_drainage": "urban",
    "urban_cooling": "urban",
    "road_development": "roads",
    "agricultural_adaptation": "agriculture",
    "wetland_restoration": "wetland",
    "solar_energy": "solar",
    "land_restoration": "restoration",
    "soil_remediation": "restoration",
    "industrial_pollution_remediation": "restoration",
    "ecological_restoration": "restoration",
    "wastewater_treatment": "wastewater",
}

PARAMETER_LABELS = {
    "carbon_rate_tc_ha_yr": "Carbon accrual rate (tC/ha/yr)",
    "flow_change_pct": "Dry-season streamflow change (%)",
    "flood_reduction_pct": "Flood peak reduction (%)",
    "soil_retention_pct": "Soil retention improvement (%)",
    "biodiversity_delta": "Biodiversity index change (points)",
    "cost_index": "Relative implementation cost index",
    "exposure_reduction_pct": "Local flood exposure reduction (%)",
    "risk_transfer_index": "Downstream risk-transfer index",
    "connectivity_delta": "Floodplain connectivity change (points)",
    "habitat_delta": "Floodplain habitat change (points)",
    "runoff_reduction_pct": "Stormwater runoff reduction (%)",
    "peak_discharge_reduction_pct": "Peak discharge reduction (%)",
    "heat_reduction_c": "Urban heat reduction (points)",
    "green_space_delta_pct": "Green-space change (%)",
    "water_quality_delta": "Water-quality change (points)",
    "market_access_gain_pct": "Market-access gain (%)",
    "landslide_risk_delta": "Landslide-risk change (points)",
    "sediment_yield_change_pct": "Sediment-yield change (%)",
    "habitat_fragmentation_delta": "Habitat-fragmentation change (points)",
    "connectivity_gain_index": "Connectivity gain index",
    "firm_generation_index": "Firm-generation index",
    "dry_flow_change_pct": "Dry-season flow change (%)",
    "sediment_trapping_pct": "Sediment trapping (%)",
    "fish_connectivity_delta": "Fish-connectivity change (points)",
    "methane_index": "Relative methane index",
    "soil_carbon_gain_tc_ha": "Soil carbon gain (tC/ha)",
    "yield_gain_pct": "Crop-yield gain (%)",
    "water_use_change_pct": "Irrigation water-use change (%)",
    "income_gain_pct": "Farm-income gain (%)",
    "adoption_index": "Adoption feasibility index",
    "carbon_gain_tc_ha_yr": "Carbon accrual rate (tC/ha/yr)",
    "generation_index": "Generation index",
    "land_use_change_pct": "Land-use conversion (%)",
    "carbon_benefit_tc_ha": "Avoided-carbon benefit (tCO2e/ha)",
    "energy_access_gain": "Energy-access gain (%)",
    "contaminant_reduction_pct": "Contaminant reduction (%)",
    "vegetation_cover_pct": "Vegetation cover change (%)",
    "pollutant_reduction_pct": "Pollutant load reduction (%)",
    "reliability_index": "Treatment reliability index",
    "exposure_reduction_pct": "Downstream exposure reduction (%)",
    "energy_index": "Energy demand index",
    "pollutant_load_reduction_pct": "Pollutant load reduction (%)",
    "treatment_reliability_index": "Treatment reliability index",
    "downstream_exposure_reduction_pct": "Downstream exposure reduction (%)",
    "energy_demand_index": "Energy demand index",
    "soil_organic_carbon_gain_tc_ha": "Soil organic carbon gain (tC/ha)",
    "contaminant_load_reduction_pct": "Contaminant load reduction (%)",
    "vegetation_cover_delta_pct": "Vegetation cover change (%)",
}

# ---------------------------------------------------------------------------
# Indicator computation
# ---------------------------------------------------------------------------


def _forest_values(
    draws: dict[str, np.ndarray], years: int, area_ha: float, rainfall_factor: float
) -> dict[str, np.ndarray]:
    carbon = draws["carbon_rate_tc_ha_yr"] * years
    flow = draws["flow_change_pct"] * rainfall_factor
    flood = np.clip(draws["flood_reduction_pct"] * rainfall_factor, -10.0, 85.0)
    soil = np.clip(draws["soil_retention_pct"], 0.0, 95.0)
    biodiversity = draws["biodiversity_delta"]
    cost = draws["cost_index"]
    scale = np.clip((area_ha / 1000.0) ** -0.05, 0.85, 1.10)
    return {
        "carbon_gain_tc_ha": carbon * scale,
        "dry_season_flow_change_pct": flow,
        "flood_peak_reduction_pct": flood,
        "soil_retention_delta_pct": soil,
        "biodiversity_delta": biodiversity,
        "cost_index": cost,
    }


def _flood_values(
    draws: dict[str, np.ndarray], years: int, area_ha: float, rainfall_factor: float
) -> dict[str, np.ndarray]:
    del years
    scale = np.clip((area_ha / 1000.0) ** -0.04, 0.90, 1.08)
    return {
        "flood_peak_reduction_pct": np.clip(
            draws["flood_reduction_pct"] * rainfall_factor * scale, -15.0, 85.0
        ),
        "population_exposure_change_pct": np.clip(
            -draws["exposure_reduction_pct"] * scale, -85.0, 5.0
        ),
        "downstream_risk_transfer_index": np.clip(
            draws["risk_transfer_index"] * rainfall_factor, 0.0, 100.0
        ),
        "floodplain_connectivity_delta": np.clip(draws["connectivity_delta"], -80.0, 80.0),
        "habitat_quality_delta": np.clip(draws["habitat_delta"], -80.0, 80.0),
        "maintenance_cost_index": np.clip(draws["cost_index"], 0.0, 100.0),
    }


def _urban_values(
    draws: dict[str, np.ndarray], years: int, area_ha: float, rainfall_factor: float
) -> dict[str, np.ndarray]:
    del years
    scale = np.clip((area_ha / 1000.0) ** -0.03, 0.90, 1.06)
    # Higher rainfall stresses drainage capacity and reduces heat benefit.
    stress = 0.65 + 0.35 * rainfall_factor
    return {
        "runoff_reduction_pct": np.clip(
            draws["runoff_reduction_pct"] * scale * stress, -10.0, 80.0
        ),
        "peak_discharge_reduction_pct": np.clip(
            draws["peak_discharge_reduction_pct"] * scale, -10.0, 80.0
        ),
        "heat_reduction_c": np.clip(draws["heat_reduction_c"], -5.0, 45.0),
        "green_space_delta_pct": np.clip(draws["green_space_delta_pct"], -40.0, 80.0),
        "water_quality_delta": np.clip(draws["water_quality_delta"], -60.0, 60.0),
        "lifecycle_cost_index": np.clip(draws["cost_index"], 0.0, 100.0),
    }


def _roads_values(
    draws: dict[str, np.ndarray], years: int, area_ha: float, rainfall_factor: float
) -> dict[str, np.ndarray]:
    del years
    scale = np.clip((area_ha / 1000.0) ** -0.02, 0.92, 1.05)
    monsoon = 0.70 + 0.30 * rainfall_factor
    return {
        "market_access_gain_pct": np.clip(draws["market_access_gain_pct"] * scale, 0.0, 90.0),
        "landslide_risk_delta": np.clip(
            draws["landslide_risk_delta"] * monsoon, -10.0, 100.0
        ),
        "sediment_yield_change_pct": np.clip(
            draws["sediment_yield_change_pct"] * monsoon, -10.0, 100.0
        ),
        "habitat_fragmentation_delta": np.clip(
            draws["habitat_fragmentation_delta"], -10.0, 100.0
        ),
        "connectivity_gain_index": np.clip(
            draws["connectivity_gain_index"], 0.0, 100.0
        ),
        "maintenance_cost_index": np.clip(draws["cost_index"], 0.0, 100.0),
    }


def _hydro_values(
    draws: dict[str, np.ndarray], years: int, area_ha: float, rainfall_factor: float
) -> dict[str, np.ndarray]:
    del years
    scale = np.clip((area_ha / 1000.0) ** -0.03, 0.90, 1.08)
    flow = 0.80 + 0.20 * rainfall_factor
    return {
        "firm_generation_index": np.clip(
            draws["firm_generation_index"] * flow * scale, 0.0, 100.0
        ),
        "dry_flow_change_pct": np.clip(draws["dry_flow_change_pct"] * flow, -90.0, 20.0),
        "sediment_trapping_pct": np.clip(
            draws["sediment_trapping_pct"] * (0.85 + 0.15 * rainfall_factor), 0.0, 100.0
        ),
        "fish_connectivity_delta": np.clip(draws["fish_connectivity_delta"], -100.0, 20.0),
        "methane_index": np.clip(draws["methane_index"], 0.0, 100.0),
        "cost_index": np.clip(draws["cost_index"], 0.0, 100.0),
    }


def _agriculture_values(
    draws: dict[str, np.ndarray], years: int, area_ha: float, rainfall_factor: float
) -> dict[str, np.ndarray]:
    del years
    scale = np.clip((area_ha / 1000.0) ** -0.02, 0.92, 1.05)
    stress = 1.0 + 0.20 * abs(rainfall_factor - 1.0)
    return {
        "soil_carbon_gain_tc_ha": np.clip(
            draws["soil_carbon_gain_tc_ha"] * scale, 0.0, 80.0
        ),
        "yield_gain_pct": np.clip(draws["yield_gain_pct"] / stress, -20.0, 60.0),
        "water_use_change_pct": np.clip(draws["water_use_change_pct"], -60.0, 20.0),
        "income_gain_pct": np.clip(draws["income_gain_pct"] / stress, -20.0, 60.0),
        "adoption_index": np.clip(draws["adoption_index"], 0.0, 100.0),
        "input_cost_index": np.clip(draws["cost_index"], 0.0, 100.0),
    }


def _wetland_values(
    draws: dict[str, np.ndarray], years: int, area_ha: float, rainfall_factor: float
) -> dict[str, np.ndarray]:
    scale = np.clip((area_ha / 1000.0) ** -0.05, 0.85, 1.10)
    return {
        "flood_peak_reduction_pct": np.clip(
            draws["flood_reduction_pct"] * rainfall_factor, -15.0, 80.0
        ),
        "carbon_gain_tc_ha": np.clip(
            draws["carbon_gain_tc_ha_yr"] * years * scale, 0.0, 300.0
        ),
        "methane_index": np.clip(draws["methane_index"], 0.0, 100.0),
        "water_quality_delta": np.clip(draws["water_quality_delta"], -40.0, 80.0),
        "biodiversity_delta": np.clip(draws["biodiversity_delta"], -40.0, 80.0),
        "cost_index": np.clip(draws["cost_index"], 0.0, 100.0),
    }


def _solar_values(
    draws: dict[str, np.ndarray], years: int, area_ha: float, rainfall_factor: float
) -> dict[str, np.ndarray]:
    del years
    scale = np.clip((area_ha / 1000.0) ** -0.02, 0.92, 1.06)
    irradiance = 1.0 - 0.10 * abs(rainfall_factor - 1.0)
    return {
        "generation_index": np.clip(
            draws["generation_index"] * irradiance * scale, 0.0, 100.0
        ),
        "land_use_change_pct": np.clip(draws["land_use_change_pct"], 0.0, 100.0),
        "habitat_delta": np.clip(draws["habitat_delta"], -80.0, 20.0),
        "carbon_benefit_tc_ha": np.clip(draws["carbon_benefit_tc_ha"], 0.0, 120.0),
        "energy_access_gain": np.clip(draws["energy_access_gain"], 0.0, 100.0),
        "cost_index": np.clip(draws["cost_index"], 0.0, 100.0),
    }


def _restoration_values(
    draws: dict[str, np.ndarray], years: int, area_ha: float, rainfall_factor: float
) -> dict[str, np.ndarray]:
    scale = np.clip((area_ha / 1000.0) ** -0.05, 0.85, 1.10)
    carbon = draws["carbon_rate_tc_ha_yr"] * years * scale
    soil = np.clip(draws["soil_retention_pct"] * rainfall_factor, 0.0, 95.0)
    contaminant = np.clip(draws["contaminant_reduction_pct"], 0.0, 95.0)
    vegetation = np.clip(draws["vegetation_cover_pct"], -20.0, 100.0)
    biodiversity = draws["biodiversity_delta"]
    cost = np.clip(draws["cost_index"], 0.0, 100.0)
    return {
        "soil_organic_carbon_gain_tc_ha": carbon,
        "soil_retention_delta_pct": soil,
        "contaminant_load_reduction_pct": contaminant,
        "vegetation_cover_delta_pct": vegetation,
        "biodiversity_delta": biodiversity,
        "cost_index": cost,
    }


def _wastewater_values(
    draws: dict[str, np.ndarray], years: int, area_ha: float, rainfall_factor: float
) -> dict[str, np.ndarray]:
    del years
    scale = np.clip((area_ha / 1000.0) ** -0.03, 0.90, 1.08)
    pollutant = np.clip(
        draws["pollutant_reduction_pct"] * scale, 0.0, 95.0
    )
    reliability = np.clip(draws["reliability_index"], 0.0, 100.0)
    quality = np.clip(draws["water_quality_delta"] * scale, -20.0, 60.0)
    exposure = np.clip(
        draws["exposure_reduction_pct"] * rainfall_factor, 0.0, 95.0
    )
    energy = np.clip(draws["energy_index"], 0.0, 100.0)
    cost = np.clip(draws["cost_index"], 0.0, 100.0)
    return {
        "pollutant_load_reduction_pct": pollutant,
        "treatment_reliability_index": reliability,
        "water_quality_delta": quality,
        "downstream_exposure_reduction_pct": exposure,
        "energy_demand_index": energy,
        "lifecycle_cost_index": cost,
    }


CATEGORY_INDICATORS: dict[str, dict[str, dict[str, Any]]] = {
    "forest": {
        "carbon_gain_tc_ha": {
            "label": "Carbon gain over horizon",
            "unit": "tC/ha",
            "direction_good": "higher",
            "provenance": "Demo carbon accrual range informed by forest carbon synthesis literature; not site-calibrated.",
        },
        "dry_season_flow_change_pct": {
            "label": "Dry-season streamflow change",
            "unit": "% of baseline",
            "direction_good": "higher",
            "provenance": "Demo flow-change range informed by streamflow-loss synthesis and regional reviews.",
        },
        "flood_peak_reduction_pct": {
            "label": "Flood peak reduction",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo range informed by watershed-restoration and floodplain literature; design-specific.",
        },
        "soil_retention_delta_pct": {
            "label": "Soil retention improvement",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo range informed by erosion-control syntheses; slope and soil dependent.",
        },
        "biodiversity_delta": {
            "label": "Biodiversity index change",
            "unit": "points (0-100 scale)",
            "direction_good": "higher",
            "provenance": "Demo composite index; not a measured species metric.",
        },
        "cost_index": {
            "label": "Relative implementation cost",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal cost estimate, not a monetary budget.",
        },
    },
    "flood": {
        "flood_peak_reduction_pct": {
            "label": "Flood peak reduction",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo structural and nature-based flood attenuation range; not a hydraulic model.",
        },
        "population_exposure_change_pct": {
            "label": "Local population exposure change",
            "unit": "% of baseline",
            "direction_good": "lower",
            "provenance": "Demo exposure-change range; population and asset exposure are not spatially modelled.",
        },
        "downstream_risk_transfer_index": {
            "label": "Downstream risk-transfer index",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal index of transferred flood risk; higher means more transfer.",
        },
        "floodplain_connectivity_delta": {
            "label": "Floodplain connectivity change",
            "unit": "points",
            "direction_good": "higher",
            "provenance": "Demo ecological-connectivity index; field survey required.",
        },
        "habitat_quality_delta": {
            "label": "Floodplain habitat change",
            "unit": "points",
            "direction_good": "higher",
            "provenance": "Demo composite habitat index; not a species-level assessment.",
        },
        "maintenance_cost_index": {
            "label": "Maintenance cost index",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal lifecycle cost estimate, not a budget.",
        },
    },
    "urban": {
        "runoff_reduction_pct": {
            "label": "Stormwater runoff reduction",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo urban hydrology range; catchment-specific modelling required.",
        },
        "peak_discharge_reduction_pct": {
            "label": "Peak discharge reduction",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo drainage-performance range; pipe and channel hydraulics not modelled.",
        },
        "heat_reduction_c": {
            "label": "Urban heat reduction",
            "unit": "index points",
            "direction_good": "higher",
            "provenance": "Demo cooling range from green-infrastructure literature; local microclimate not modelled.",
        },
        "green_space_delta_pct": {
            "label": "Green-space change",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo land-cover change estimate; parcel-level design not assessed.",
        },
        "water_quality_delta": {
            "label": "Water-quality change",
            "unit": "points",
            "direction_good": "higher",
            "provenance": "Demo pollutant-load index; monitoring data required.",
        },
        "lifecycle_cost_index": {
            "label": "Lifecycle cost index",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal lifecycle cost estimate, not a budget.",
        },
    },
    "roads": {
        "market_access_gain_pct": {
            "label": "Market-access gain",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo accessibility estimate; travel-time and market data not modelled.",
        },
        "landslide_risk_delta": {
            "label": "Landslide-risk change",
            "unit": "points",
            "direction_good": "lower",
            "provenance": "Demo geotechnical screening range; slope stability not modelled.",
        },
        "sediment_yield_change_pct": {
            "label": "Sediment-yield change",
            "unit": "%",
            "direction_good": "lower",
            "provenance": "Demo erosion-response range; catchment sediment data not supplied.",
        },
        "habitat_fragmentation_delta": {
            "label": "Habitat-fragmentation change",
            "unit": "points",
            "direction_good": "lower",
            "provenance": "Demo landscape-fragmentation index; spatial analysis not performed.",
        },
        "connectivity_gain_index": {
            "label": "Connectivity gain index",
            "unit": "index (0-100)",
            "direction_good": "higher",
            "provenance": "Demo accessibility and network index; not a transport model.",
        },
        "maintenance_cost_index": {
            "label": "Maintenance cost index",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal maintenance estimate, not a budget.",
        },
    },
    "hydro": {
        "firm_generation_index": {
            "label": "Firm-generation index",
            "unit": "index (0-100)",
            "direction_good": "higher",
            "provenance": "Demo generation index; not an energy-yield model.",
        },
        "dry_flow_change_pct": {
            "label": "Dry-season flow change",
            "unit": "% of baseline",
            "direction_good": "higher",
            "provenance": "Demo hydrological range; site flow records required.",
        },
        "sediment_trapping_pct": {
            "label": "Sediment trapping",
            "unit": "%",
            "direction_good": "lower",
            "provenance": "Demo reservoir sedimentation range; bathymetry not modelled.",
        },
        "fish_connectivity_delta": {
            "label": "Fish-connectivity change",
            "unit": "points",
            "direction_good": "higher",
            "provenance": "Demo ecological connectivity index; species surveys required.",
        },
        "methane_index": {
            "label": "Relative methane index",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal reservoir-methane index; not a measured flux.",
        },
        "cost_index": {
            "label": "Relative capital cost",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal capital cost estimate, not a budget.",
        },
    },
    "agriculture": {
        "soil_carbon_gain_tc_ha": {
            "label": "Soil carbon gain",
            "unit": "tC/ha",
            "direction_good": "higher",
            "provenance": "Demo soil-carbon range; soil sampling required.",
        },
        "yield_gain_pct": {
            "label": "Crop-yield change",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo agronomic range; variety and season not modelled.",
        },
        "water_use_change_pct": {
            "label": "Irrigation water-use change",
            "unit": "%",
            "direction_good": "lower",
            "provenance": "Demo water-balance range; canal and farm hydraulics not modelled.",
        },
        "income_gain_pct": {
            "label": "Farm-income change",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo socioeconomic range; market prices not modelled.",
        },
        "adoption_index": {
            "label": "Adoption feasibility",
            "unit": "index (0-100)",
            "direction_good": "higher",
            "provenance": "Demo extension and adoption index; household survey required.",
        },
        "input_cost_index": {
            "label": "Input cost index",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal input cost estimate, not a budget.",
        },
    },
    "wetland": {
        "flood_peak_reduction_pct": {
            "label": "Flood peak reduction",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo wetland-storage range; hydraulic modelling required.",
        },
        "carbon_gain_tc_ha": {
            "label": "Carbon gain over horizon",
            "unit": "tC/ha",
            "direction_good": "higher",
            "provenance": "Demo wetland carbon range; not site-calibrated.",
        },
        "methane_index": {
            "label": "Relative methane index",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal methane index; not a measured flux.",
        },
        "water_quality_delta": {
            "label": "Water-quality change",
            "unit": "points",
            "direction_good": "higher",
            "provenance": "Demo pollutant-retention index; monitoring required.",
        },
        "biodiversity_delta": {
            "label": "Biodiversity change",
            "unit": "points",
            "direction_good": "higher",
            "provenance": "Demo composite biodiversity index.",
        },
        "cost_index": {
            "label": "Relative implementation cost",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal cost estimate, not a budget.",
        },
    },
    "solar": {
        "generation_index": {
            "label": "Generation index",
            "unit": "index (0-100)",
            "direction_good": "higher",
            "provenance": "Demo generation index; irradiance and grid data required.",
        },
        "land_use_change_pct": {
            "label": "Land-use conversion",
            "unit": "%",
            "direction_good": "lower",
            "provenance": "Demo land-conversion estimate; parcel design not assessed.",
        },
        "habitat_delta": {
            "label": "Habitat-quality change",
            "unit": "points",
            "direction_good": "higher",
            "provenance": "Demo habitat index; field survey required.",
        },
        "carbon_benefit_tc_ha": {
            "label": "Avoided-carbon benefit",
            "unit": "tCO2e/ha",
            "direction_good": "higher",
            "provenance": "Demo displacement estimate; grid emission factors not modelled.",
        },
        "energy_access_gain": {
            "label": "Energy-access gain",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo access index; household data required.",
        },
        "cost_index": {
            "label": "Relative implementation cost",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal cost estimate, not a budget.",
        },
    },
    "restoration": {
        "soil_organic_carbon_gain_tc_ha": {
            "label": "Soil organic carbon gain",
            "unit": "tC/ha",
            "direction_good": "higher",
            "provenance": "Demo soil-carbon accrual range; site soil sampling required.",
        },
        "soil_retention_delta_pct": {
            "label": "Soil retention improvement",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo erosion-control range; slope, cover and rainfall dependent.",
        },
        "contaminant_load_reduction_pct": {
            "label": "Contaminant load reduction",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo remediation screening proxy; not a measured cleanup standard.",
        },
        "vegetation_cover_delta_pct": {
            "label": "Vegetation cover change",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo land-cover response range; field survey required.",
        },
        "biodiversity_delta": {
            "label": "Biodiversity index change",
            "unit": "points (0-100 scale)",
            "direction_good": "higher",
            "provenance": "Demo composite index; not a species-level measurement.",
        },
        "cost_index": {
            "label": "Relative implementation cost",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal cost estimate, not a budget.",
        },
    },
    "wastewater": {
        "pollutant_load_reduction_pct": {
            "label": "Pollutant load reduction",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo treatment-performance range; influent monitoring required.",
        },
        "treatment_reliability_index": {
            "label": "Treatment reliability",
            "unit": "index (0-100)",
            "direction_good": "higher",
            "provenance": "Demo operational-reliability index; not a plant simulation.",
        },
        "water_quality_delta": {
            "label": "Receiving-water quality change",
            "unit": "points",
            "direction_good": "higher",
            "provenance": "Demo water-quality index; discharge and river monitoring required.",
        },
        "downstream_exposure_reduction_pct": {
            "label": "Downstream exposure reduction",
            "unit": "%",
            "direction_good": "higher",
            "provenance": "Demo exposure proxy; population and hydrology not spatially modelled.",
        },
        "energy_demand_index": {
            "label": "Energy demand",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal energy estimate, not a metered load.",
        },
        "lifecycle_cost_index": {
            "label": "Lifecycle cost",
            "unit": "index (0-100)",
            "direction_good": "lower",
            "provenance": "Demo ordinal lifecycle cost estimate, not a budget.",
        },
    },
}

CATEGORY_VALUES: dict[
    str, Callable[[dict[str, np.ndarray], int, float, float], dict[str, np.ndarray]]
] = {
    "forest": _forest_values,
    "flood": _flood_values,
    "urban": _urban_values,
    "roads": _roads_values,
    "hydro": _hydro_values,
    "agriculture": _agriculture_values,
    "wetland": _wetland_values,
    "solar": _solar_values,
    "restoration": _restoration_values,
    "wastewater": _wastewater_values,
}

CATEGORY_WEIGHTS: dict[str, dict[str, float]] = {
    "forest": {
        "carbon_gain_tc_ha": 1.0,
        "dry_season_flow_change_pct": -1.0,
        "flood_peak_reduction_pct": 1.0,
        "soil_retention_delta_pct": 1.0,
        "biodiversity_delta": 1.0,
        "cost_index": -1.0,
    },
    "flood": {
        "flood_peak_reduction_pct": 1.0,
        "population_exposure_change_pct": 1.0,
        "downstream_risk_transfer_index": -1.0,
        "floodplain_connectivity_delta": 1.0,
        "habitat_quality_delta": 1.0,
        "maintenance_cost_index": -1.0,
    },
    "urban": {
        "runoff_reduction_pct": 1.0,
        "peak_discharge_reduction_pct": 1.0,
        "heat_reduction_c": 1.0,
        "green_space_delta_pct": 1.0,
        "water_quality_delta": 1.0,
        "lifecycle_cost_index": -1.0,
    },
    "roads": {
        "market_access_gain_pct": 1.0,
        "landslide_risk_delta": -1.0,
        "sediment_yield_change_pct": -1.0,
        "habitat_fragmentation_delta": -1.0,
        "connectivity_gain_index": 1.0,
        "maintenance_cost_index": -1.0,
    },
    "hydro": {
        "firm_generation_index": 1.0,
        "dry_flow_change_pct": 1.0,
        "sediment_trapping_pct": -1.0,
        "fish_connectivity_delta": 1.0,
        "methane_index": -1.0,
        "cost_index": -1.0,
    },
    "agriculture": {
        "soil_carbon_gain_tc_ha": 1.0,
        "yield_gain_pct": 1.0,
        "water_use_change_pct": 1.0,
        "income_gain_pct": 1.0,
        "adoption_index": 1.0,
        "input_cost_index": -1.0,
    },
    "wetland": {
        "flood_peak_reduction_pct": 1.0,
        "carbon_gain_tc_ha": 1.0,
        "methane_index": -1.0,
        "water_quality_delta": 1.0,
        "biodiversity_delta": 1.0,
        "cost_index": -1.0,
    },
    "solar": {
        "generation_index": 1.0,
        "land_use_change_pct": -1.0,
        "habitat_delta": 1.0,
        "carbon_benefit_tc_ha": 1.0,
        "energy_access_gain": 1.0,
        "cost_index": -1.0,
    },
    "restoration": {
        "soil_organic_carbon_gain_tc_ha": 1.0,
        "soil_retention_delta_pct": 1.0,
        "contaminant_load_reduction_pct": 1.0,
        "vegetation_cover_delta_pct": 1.0,
        "biodiversity_delta": 1.0,
        "cost_index": -1.0,
    },
    "wastewater": {
        "pollutant_load_reduction_pct": 1.0,
        "treatment_reliability_index": 1.0,
        "water_quality_delta": 1.0,
        "downstream_exposure_reduction_pct": 1.0,
        "energy_demand_index": -1.0,
        "lifecycle_cost_index": -1.0,
    },
}

INDICATOR_DEFS = CATEGORY_INDICATORS["forest"]

# ---------------------------------------------------------------------------
# Correlated uncertainty
# ---------------------------------------------------------------------------
#
# The draw engine uses a Gaussian copula: latent multivariate normal draws are
# mapped to uniforms, then through each parameter's triangular quantile
# function. Target coefficients below are DEMO elicitations of the direction
# and rough strength of dependence between inputs. They are not fitted to local
# data. The matrix is projected to the nearest positive-semidefinite correlation
# matrix so a draw is always mathematically valid.

CATEGORY_CORRELATION_PAIRS: dict[str, list[tuple[str, str, float]]] = {
    "forest": [
        ("carbon_rate_tc_ha_yr", "soil_retention_pct", 0.50),
        ("carbon_rate_tc_ha_yr", "biodiversity_delta", 0.45),
        ("soil_retention_pct", "biodiversity_delta", 0.55),
        ("flow_change_pct", "flood_reduction_pct", 0.35),
    ],
    "flood": [
        ("flood_reduction_pct", "exposure_reduction_pct", 0.55),
        ("flood_reduction_pct", "risk_transfer_index", 0.45),
        ("connectivity_delta", "habitat_delta", 0.60),
    ],
    "urban": [
        ("runoff_reduction_pct", "peak_discharge_reduction_pct", 0.55),
        ("runoff_reduction_pct", "green_space_delta_pct", 0.50),
        ("green_space_delta_pct", "heat_reduction_c", 0.45),
        ("green_space_delta_pct", "water_quality_delta", 0.40),
    ],
    "roads": [
        ("landslide_risk_delta", "sediment_yield_change_pct", 0.55),
        ("landslide_risk_delta", "habitat_fragmentation_delta", 0.40),
        ("market_access_gain_pct", "connectivity_gain_index", 0.50),
    ],
    "hydro": [
        ("firm_generation_index", "dry_flow_change_pct", 0.30),
        ("sediment_trapping_pct", "methane_index", 0.50),
        ("sediment_trapping_pct", "fish_connectivity_delta", -0.35),
        ("fish_connectivity_delta", "methane_index", -0.25),
    ],
    "agriculture": [
        ("yield_gain_pct", "income_gain_pct", 0.60),
        ("soil_carbon_gain_tc_ha", "water_use_change_pct", -0.30),
        ("adoption_index", "income_gain_pct", 0.35),
    ],
    "wetland": [
        ("flood_reduction_pct", "water_quality_delta", 0.45),
        ("carbon_gain_tc_ha_yr", "methane_index", 0.35),
        ("biodiversity_delta", "water_quality_delta", 0.40),
    ],
    "solar": [
        ("generation_index", "energy_access_gain", 0.50),
        ("land_use_change_pct", "habitat_delta", -0.50),
        ("carbon_benefit_tc_ha", "generation_index", 0.35),
    ],
    "restoration": [
        ("carbon_rate_tc_ha_yr", "vegetation_cover_pct", 0.45),
        ("carbon_rate_tc_ha_yr", "soil_retention_pct", 0.40),
        ("soil_retention_pct", "contaminant_reduction_pct", 0.30),
        ("vegetation_cover_pct", "biodiversity_delta", 0.50),
    ],
    "wastewater": [
        ("pollutant_reduction_pct", "water_quality_delta", 0.55),
        ("reliability_index", "exposure_reduction_pct", 0.40),
        ("energy_index", "cost_index", 0.45),
        ("pollutant_reduction_pct", "exposure_reduction_pct", 0.35),
    ],
}

CORRELATION_MODE_NOTE = (
    "Correlated mode maps latent Gaussian draws through each triangular "
    "distribution using demo dependence assumptions; it is not a fitted copula."
)

IMPLEMENTATION_LIMITS = [
    "Parameter ranges are demo estimates assembled from literature directions, not local measurements.",
    "Input dependence uses demo-ranked pair assumptions, not locally fitted correlations.",
    "Indicators are simple deterministic formulas, not a calibrated ecosystem model.",
    "The horizon is treated as a single endpoint; no interannual climate variability is simulated.",
    "Outcomes should be reviewed by domain experts before informing policy or investment.",
]


class UnsupportedCategoryError(ValueError):
    """Raised when an assessment has no supported simulation family."""


def category_for_analysis(analysis: Analysis) -> str:
    category = INTERVENTION_CATEGORY.get(analysis.intervention_type)
    if category:
        return category
    if analysis.matched_intervention_node_id:
        node_id = analysis.matched_intervention_node_id
        for key, profile in ALTERNATIVES.items():
            if profile.get("category") and key in node_id:
                return str(profile["category"])
    return "unclassified"


def ensure_supported_category(category: str) -> None:
    if category not in CATEGORY_VALUES:
        raise UnsupportedCategoryError(
            "This assessment has no supported simulation family. Confirm the "
            "intervention category on the assessment before simulating."
        )


def alternatives_for_category(category: str) -> list[str]:
    return list(ALTERNATIVE_GROUPS.get(category, []))


def default_alternative_for(category: str) -> str:
    options = alternatives_for_category(category)
    if not options:
        raise UnsupportedCategoryError(
            f"No alternatives are configured for category '{category}'."
        )
    return options[0]


def resolve_profile(category: str, alternative: str) -> tuple[str, dict[str, Any]]:
    ensure_supported_category(category)
    options = alternatives_for_category(category)
    if not options:
        raise UnsupportedCategoryError(
            f"No alternatives are configured for category '{category}'."
        )
    key = alternative if alternative in options else options[0]
    return key, ALTERNATIVES[key]


def _rank(values: np.ndarray) -> np.ndarray:
    order = values.argsort()
    ranks = np.empty_like(order, dtype=np.float64)
    ranks[order] = np.arange(len(values), dtype=np.float64)
    return ranks


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    if a.size < 3:
        return 0.0
    ra, rb = _rank(a), _rank(b)
    ra = ra - ra.mean()
    rb = rb - rb.mean()
    denominator = float(np.sqrt((ra**2).sum() * (rb**2).sum()))
    if denominator == 0.0:
        return 0.0
    return float((ra * rb).sum() / denominator)


def _draw(
    rng: np.random.Generator,
    triplets: dict[str, tuple[float, float, float]],
    iterations: int,
) -> dict[str, np.ndarray]:
    draws: dict[str, np.ndarray] = {}
    for name, (mode, low, high) in triplets.items():
        draws[name] = rng.triangular(low, mode, high, size=iterations)
    return draws


def _nearest_correlation(matrix: np.ndarray) -> np.ndarray:
    """Project a symmetric matrix onto the nearest correlation matrix (eigenvalue clipping)."""
    values, vectors = np.linalg.eigh(matrix)
    values = np.clip(values, 1e-6, None)
    projected = vectors @ np.diag(values) @ vectors.T
    scales = np.sqrt(np.diag(projected))
    return projected / np.outer(scales, scales)


def _correlation_matrix(
    names: list[str], pairs: list[tuple[str, str, float]]
) -> np.ndarray:
    size = len(names)
    matrix = np.eye(size, dtype=np.float64)
    index = {name: position for position, name in enumerate(names)}
    for first, second, rho in pairs:
        if first in index and second in index:
            i, j = index[first], index[second]
            matrix[i, j] = rho
            matrix[j, i] = rho
    return _nearest_correlation(matrix)


def _triangular_ppf(
    uniforms: np.ndarray, low: float, mode: float, high: float
) -> np.ndarray:
    """Vectorised inverse CDF of a triangular distribution."""
    span = high - low
    if span <= 0:
        return np.full_like(uniforms, low)
    split = (mode - low) / span
    lower = low + np.sqrt(np.clip(uniforms * span * (mode - low), 0.0, None))
    upper = high - np.sqrt(np.clip((1.0 - uniforms) * span * (high - mode), 0.0, None))
    return np.where(uniforms < split, lower, upper)


def _standard_normal_cdf(values: np.ndarray) -> np.ndarray:
    erf = np.frompyfunc(math.erf, 1, 1)
    return 0.5 * (1.0 + erf(values / math.sqrt(2.0))).astype(np.float64)


def _draw_correlated(
    rng: np.random.Generator,
    triplets: dict[str, tuple[float, float, float]],
    iterations: int,
    pairs: list[tuple[str, str, float]],
) -> dict[str, np.ndarray]:
    names = list(triplets)
    correlation = _correlation_matrix(names, pairs)
    cholesky = np.linalg.cholesky(correlation)
    latent = rng.standard_normal((iterations, len(names))) @ cholesky.T
    uniforms = np.clip(_standard_normal_cdf(latent), 1e-9, 1.0 - 1e-9)
    draws: dict[str, np.ndarray] = {}
    for position, name in enumerate(names):
        mode, low, high = triplets[name]
        draws[name] = _triangular_ppf(uniforms[:, position], low, mode, high)
    return draws


def _realized_correlations(
    draws: dict[str, np.ndarray],
    pairs: list[tuple[str, str, float]],
    mode: str,
) -> list[CorrelationPair]:
    results: list[CorrelationPair] = []
    for first, second, rho in pairs:
        if first not in draws or second not in draws:
            continue
        target = rho if mode == "correlated" else 0.0
        results.append(
            CorrelationPair(
                parameter_a=first,
                parameter_b=second,
                label_a=PARAMETER_LABELS.get(first, first),
                label_b=PARAMETER_LABELS.get(second, second),
                target_rho=round(target, 3),
                realized_rho=round(_spearman(draws[first], draws[second]), 3),
                group="demo-pair",
            )
        )
    return results


def _histogram(sample: np.ndarray) -> list[HistogramBin]:
    counts, edges = np.histogram(sample, bins=14)
    return [
        HistogramBin(
            x0=round(float(edges[index]), 3),
            x1=round(float(edges[index + 1]), 3),
            count=int(counts[index]),
        )
        for index in range(len(counts))
    ]


def _indicator_results(
    values: dict[str, np.ndarray], category: str
) -> list[IndicatorResult]:
    results: list[IndicatorResult] = []
    for key, definition in CATEGORY_INDICATORS[category].items():
        sample = values[key]
        median = float(np.median(sample))
        results.append(
            IndicatorResult(
                key=key,
                label=str(definition["label"]),
                unit=str(definition["unit"]),
                baseline_median=0.0,
                intervention_median=round(median, 2),
                delta_median=round(median, 2),
                delta_p05=round(float(np.percentile(sample, 5)), 2),
                delta_p95=round(float(np.percentile(sample, 95)), 2),
                provenance=str(definition["provenance"]),
                direction_good=str(definition["direction_good"]),
                note=f"Demo Monte Carlo estimate, {len(sample)} draws.",
                histogram=_histogram(sample),
            )
        )
    return results


def _sensitivity(
    draws: dict[str, np.ndarray], values: dict[str, np.ndarray], category: str
) -> list[SensitivityItem]:
    weights = CATEGORY_WEIGHTS[category]
    composite = np.mean(
        [values[key] * weight for key, weight in weights.items()], axis=0
    )
    items: list[SensitivityItem] = []
    for name, sample in draws.items():
        rho = _spearman(sample, composite)
        items.append(
            SensitivityItem(
                parameter=name,
                label=PARAMETER_LABELS.get(name, name),
                rank_correlation=round(rho, 3),
                importance=round(abs(rho), 3),
            )
        )
    items.sort(key=lambda item: item.importance, reverse=True)
    return items


def _parameter_summary(
    draws: dict[str, np.ndarray],
    triplet_spec: dict[str, tuple[float, float, float]],
) -> list[dict[str, Any]]:
    summary = []
    for name, (mode, low, high) in triplet_spec.items():
        sample = draws[name]
        summary.append(
            {
                "parameter": name,
                "label": PARAMETER_LABELS.get(name, name),
                "mode": mode,
                "range": [low, high],
                "sample_median": round(float(np.median(sample)), 3),
                "sample_p05": round(float(np.percentile(sample, 5)), 3),
                "sample_p95": round(float(np.percentile(sample, 95)), 3),
            }
        )
    return summary


def simulate_scenario(
    db: Session,
    analysis: Analysis,
    options: SimulationOptions,
    *,
    persist: bool = True,
) -> ScenarioResponse:
    category = category_for_analysis(analysis)
    ensure_supported_category(category)
    alternative, profile = resolve_profile(category, options.alternative)
    rainfall_factor = options.rainfall_factor
    research_note: str | None = None
    if analysis.research_run_id and abs(options.rainfall_factor - 1.0) < 1e-9:
        research = db.get(ResearchRun, analysis.research_run_id)
        if research is not None:
            suggested = (research.simulation_inputs or {}).get(
                "rainfall_factor_suggested"
            )
            if isinstance(suggested, (int, float)):
                rainfall_factor = max(0.5, min(1.5, float(suggested)))
                research_note = (
                    "Rainfall factor default taken from the linked live research "
                    f"run ({research.id}): {rainfall_factor:.2f}, derived from "
                    "retrieved climatology with a labelled heuristic."
                )
    triplet_spec: dict[str, tuple[float, float, float]] = dict(profile["parameters"])
    for name, override in options.parameter_overrides.items():
        if name in triplet_spec:
            mode, low, high = triplet_spec[name]
            triplet_spec[name] = (override, min(low, override), max(high, override))

    rng = np.random.default_rng(options.seed)
    correlation_pairs = [
        pair
        for pair in CATEGORY_CORRELATION_PAIRS.get(category, [])
        if pair[0] in triplet_spec and pair[1] in triplet_spec
    ]
    if options.uncertainty_mode == "correlated" and correlation_pairs:
        draws = _draw_correlated(rng, triplet_spec, options.iterations, correlation_pairs)
    else:
        draws = _draw(rng, triplet_spec, options.iterations)
    correlations = _realized_correlations(draws, correlation_pairs, options.uncertainty_mode)
    values = CATEGORY_VALUES[category](
        draws,
        years=options.years,
        area_ha=options.area_ha,
        rainfall_factor=rainfall_factor,
    )
    indicators = _indicator_results(values, category)
    sensitivity = _sensitivity(draws, values, category)
    parameter_summary = _parameter_summary(draws, triplet_spec)
    mode_label = (
        "correlated Gaussian-copula draws"
        if options.uncertainty_mode == "correlated" and correlation_pairs
        else "independent draws"
    )
    assumptions = [
        f"Alternative: {profile['label']} — {profile['description']}",
        f"Intervention family: {CATEGORY_LABELS[category]}.",
        f"Area: {options.area_ha:,.0f} ha; horizon: {options.years} years; rainfall factor: {rainfall_factor:.2f}.",
        f"{options.iterations} {mode_label} with seed {options.seed}.",
        "Baseline is current land use with zero net change on each indicator.",
        "Area scaling factor ranges from 0.85 to 1.10 for per-hectare outcomes.",
    ]
    if research_note:
        assumptions.append(research_note)
    if options.uncertainty_mode == "correlated" and correlation_pairs:
        assumptions.append(CORRELATION_MODE_NOTE)
    provenance = {
        "engine": "adaptx-demo-monte-carlo",
        "version": 3,
        "category": category,
        "seed": options.seed,
        "iterations": options.iterations,
        "alternative": alternative,
        "uncertainty_mode": options.uncertainty_mode,
        "correlation_pair_count": len(correlation_pairs),
        "research_run_id": analysis.research_run_id,
        "effective_rainfall_factor": rainfall_factor,
        "baseline": "current land use (zero delta)",
        "data_status": "demo ranges; replace with local measurements before decision use",
    }

    run_id = f"scn_{uuid.uuid4().hex[:16]}"
    created_at = datetime.now(timezone.utc)
    if persist:
        db.add(
            ScenarioRun(
                id=run_id,
                analysis_id=analysis.id,
                name=f"{profile['label']} — {options.years}y",
                kind="monte_carlo",
                inputs={
                    **options.model_dump(),
                    "resolved_alternative": alternative,
                    "category": category,
                    "rainfall_factor": rainfall_factor,
                    "research_run_id": analysis.research_run_id,
                },
                results={
                    "indicators": [indicator.model_dump() for indicator in indicators],
                    "sensitivity": [item.model_dump() for item in sensitivity],
                },
                uncertainty={
                    "parameter_summary": parameter_summary,
                    "correlations": [item.model_dump() for item in correlations],
                    "mode": options.uncertainty_mode,
                },
                assumptions=assumptions,
                provenance=provenance,
            )
        )
        db.commit()

    return ScenarioResponse(
        id=run_id,
        analysis_id=analysis.id,
        scenario=alternative,
        scenario_label=profile["label"],
        indicators=indicators,
        sensitivity=sensitivity,
        parameter_summary=parameter_summary,
        correlations=correlations,
        uncertainty_mode=options.uncertainty_mode,
        assumptions=assumptions,
        limitations=IMPLEMENTATION_LIMITS + list(profile["caveats"]),
        provenance=provenance,
        created_at=created_at,
    )
