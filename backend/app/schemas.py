"""Pydantic request and response contracts."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Documents and evidence
# ---------------------------------------------------------------------------


class DocumentSummary(ORMModel):
    id: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    url: str | None = None
    source_type: str
    license: str | None = None
    is_demo: bool
    ingestion_status: str
    page_count: int | None = None
    created_at: datetime
    relationship_count: int = 0
    chunk_count: int = 0
    abstract_excerpt: str = ""
    extraction_mode: str = "curated-demo"
    extraction_model: str | None = None


class ChunkOut(ORMModel):
    id: str
    chunk_index: int
    content: str
    page: str | None = None
    paragraph: int | None = None
    embedding_model: str


class RelationshipOut(ORMModel):
    id: str
    source_node_id: str
    target_node_id: str
    source_label: str = ""
    target_label: str = ""
    relation_type: str
    polarity: int
    description: str
    evidence_class: str
    evidence_strength: str
    confidence: float
    document_id: str | None = None
    document_title: str | None = None
    doi: str | None = None
    page_ref: str | None = None
    excerpt: str
    conditions: list[str] = Field(default_factory=list)
    geo_scope: str
    temporal_scope: str
    time_lag_years: float | None = None
    contradicting_evidence: list[dict[str, Any]] = Field(default_factory=list)
    is_inferred: bool
    is_demo: bool


class DocumentDetail(DocumentSummary):
    abstract: str
    access_url: str | None = None
    chunks: list[ChunkOut] = Field(default_factory=list)
    relationships: list[RelationshipOut] = Field(default_factory=list)


class DocumentListResponse(BaseModel):
    total: int
    items: list[DocumentSummary]


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------


class NodeOut(ORMModel):
    id: str
    label: str
    node_type: str
    description: str
    aliases: list[str] = Field(default_factory=list)
    geo_scope: str
    is_adverse: bool
    relationship_count: int = 0


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relation_type: str
    polarity: int
    confidence: float
    evidence_class: str
    evidence_strength: str
    label: str
    geo_scope: str
    time_lag_years: float | None = None
    document_id: str | None = None
    document_title: str | None = None
    doi: str | None = None
    page_ref: str | None = None
    excerpt: str
    conditions: list[str] = Field(default_factory=list)
    is_inferred: bool
    counterevidence_count: int = 0


class GraphResponse(BaseModel):
    nodes: list[NodeOut]
    edges: list[GraphEdge]
    node_count: int
    edge_count: int
    filters: dict[str, Any] = Field(default_factory=dict)
    notice: str = (
        "Edges represent documented or explicitly labelled inferred relationships. "
        "Correlation does not imply causation."
    )


class GraphNodeDetail(BaseModel):
    node: NodeOut
    incoming: list[RelationshipOut]
    outgoing: list[RelationshipOut]


# ---------------------------------------------------------------------------
# Analysis and pathways
# ---------------------------------------------------------------------------


class AnalysisExtractRequest(BaseModel):
    intervention_text: str = Field(min_length=20, max_length=8000)
    location: str | None = Field(default=None, max_length=256)
    time_horizon_years: int | None = Field(default=20, ge=1, le=200)
    objectives: list[str] = Field(default_factory=list)


class AnalysisDraft(BaseModel):
    title: str
    intervention_type: str
    matched_intervention_node_id: str | None = None
    intended_benefits: list[str]
    location: str
    country: str
    geo_scope: str
    ecosystems: list[str]
    environmental_variables: list[str]
    affected_populations: list[str]
    time_horizon_years: int
    assumptions: list[str]
    extraction_mode: str
    confidence: float = Field(ge=0.0, le=1.0)
    notes: list[str] = Field(default_factory=list)


class AnalysisCreate(AnalysisDraft):
    intervention_text: str = Field(min_length=20, max_length=8000)


class AnalysisOut(ORMModel):
    id: str
    title: str
    intervention_text: str
    intervention_type: str
    matched_intervention_node_id: str | None = None
    location: str
    country: str
    geo_scope: str
    intended_benefits: list[str] = Field(default_factory=list)
    ecosystems: list[str] = Field(default_factory=list)
    environmental_variables: list[str] = Field(default_factory=list)
    affected_populations: list[str] = Field(default_factory=list)
    time_horizon_years: int
    assumptions: list[str] = Field(default_factory=list)
    extraction_mode: str
    extraction_payload: dict[str, Any] = Field(default_factory=dict)
    status: str
    summary: str
    created_at: datetime
    updated_at: datetime
    last_run_at: datetime | None = None
    pathway_count: int = 0
    supported_pathway_count: int = 0


class AnalysisListResponse(BaseModel):
    total: int
    items: list[AnalysisOut]


class AnalysisRunResponse(BaseModel):
    analysis: AnalysisOut
    pathways_created: int
    message: str
    mode: str


class PathwayNodeSnapshot(BaseModel):
    id: str
    label: str
    node_type: str
    is_adverse: bool = False


class PathwayEdgeSnapshot(BaseModel):
    id: str
    source: str
    target: str
    relation_type: str
    polarity: int
    confidence: float
    evidence_class: str
    evidence_strength: str
    document_id: str | None = None
    document_title: str | None = None
    doi: str | None = None
    page_ref: str | None = None
    excerpt: str
    geo_scope: str
    conditions: list[str] = Field(default_factory=list)
    is_inferred: bool
    contradicting_evidence: list[dict[str, Any]] = Field(default_factory=list)


class PathwayOut(ORMModel):
    id: str
    analysis_id: str
    name: str
    node_sequence: list[dict[str, Any]]
    edge_ids: list[str]
    hops: int
    score: float
    classification: str
    factor_scores: dict[str, float]
    explanation: dict[str, Any]
    counterevidence: list[dict[str, Any]]
    unsupported_edges: list[str]
    review_status: str
    reviewer_note: str
    created_at: datetime
    edges: list[PathwayEdgeSnapshot] = Field(default_factory=list)


class PathwayReviewUpdate(BaseModel):
    review_status: Literal["unreviewed", "under_review", "expert_validated", "rejected"]
    reviewer_note: str = Field(default="", max_length=4000)


# ---------------------------------------------------------------------------
# RAG
# ---------------------------------------------------------------------------


class RagRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=12)
    document_ids: list[str] | None = None


class RagCitation(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    page: str | None = None
    excerpt: str
    score: float


class RagResponse(BaseModel):
    answer: str
    mode: str
    citations: list[RagCitation]
    caveat: str
    provider_model: str | None = None


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

class DashboardMetric(BaseModel):
    key: str
    label: str
    value: int
    hint: str
    tone: str = "neutral"


class DashboardActivity(BaseModel):
    id: str
    kind: str
    title: str
    detail: str
    created_at: datetime
    entity_id: str | None = None


class DashboardAnalysis(BaseModel):
    id: str
    title: str
    intervention_type: str
    location: str
    status: str
    created_at: datetime
    pathway_count: int
    supported_count: int


class DashboardPathway(BaseModel):
    id: str
    name: str
    classification: str
    score: float
    analysis_id: str
    analysis_title: str
    created_at: datetime


class NepalSite(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    theme: str
    note: str


class DashboardResponse(BaseModel):
    metrics: list[DashboardMetric]
    recent_analyses: list[DashboardAnalysis]
    recent_discoveries: list[DashboardPathway]
    activity: list[DashboardActivity]
    nepal_sites: list[NepalSite]
    data_notice: str
    mode: dict[str, str]


# ---------------------------------------------------------------------------
# Scenario lab / comparison
# ---------------------------------------------------------------------------


class SimulationOptions(BaseModel):
    alternative: str = "native_restoration"
    rainfall_factor: float = Field(default=1.0, ge=0.5, le=1.5)
    area_ha: float = Field(default=1000.0, gt=0, le=1_000_000)
    years: int = Field(default=20, ge=1, le=100)
    iterations: int = Field(default=1500, ge=200, le=20000)
    seed: int = Field(default=42, ge=0)
    parameter_overrides: dict[str, float] = Field(default_factory=dict)


class IndicatorResult(BaseModel):
    key: str
    label: str
    unit: str
    baseline_median: float
    intervention_median: float
    delta_median: float
    delta_p05: float
    delta_p95: float
    provenance: str
    direction_good: str
    note: str


class SensitivityItem(BaseModel):
    parameter: str
    label: str
    rank_correlation: float
    importance: float


class ScenarioResponse(BaseModel):
    id: str | None = None
    analysis_id: str
    scenario: str
    scenario_label: str
    indicators: list[IndicatorResult]
    sensitivity: list[SensitivityItem]
    parameter_summary: list[dict[str, Any]]
    assumptions: list[str]
    limitations: list[str]
    provenance: dict[str, Any]
    created_at: datetime | None = None


class ComparisonRequest(BaseModel):
    analysis_id: str
    alternatives: list[str] = Field(
        default_factory=lambda: [
            "monoculture_plantation",
            "native_restoration",
            "assisted_regeneration",
            "watershed_restoration",
        ],
        min_length=2,
        max_length=8,
    )
    area_ha: float = Field(default=1000.0, gt=0, le=1_000_000)
    years: int = Field(default=20, ge=1, le=100)
    iterations: int = Field(default=600, ge=100, le=5000)
    seed: int = Field(default=42, ge=0)


class AlternativeResult(BaseModel):
    key: str
    label: str
    description: str
    objectives: dict[str, float]
    uncertainty: dict[str, dict[str, float]]
    is_pareto_efficient: bool
    caveats: list[str]


class ComparisonResponse(BaseModel):
    id: str | None = None
    analysis_id: str
    alternatives: list[AlternativeResult]
    pareto_keys: list[str]
    objective_labels: dict[str, str]
    trade_off_summary: str
    assumptions: list[str]
    created_at: datetime | None = None


# ---------------------------------------------------------------------------
# System and health
# ---------------------------------------------------------------------------


class SystemStatus(BaseModel):
    name: str
    version: str
    environment: str
    llm_mode: str
    llm_model: str | None = None
    embedding_mode: str
    embedding_model: str
    database: str
    demo_data_enabled: bool
    document_count: int
    relationship_count: int
    pathway_count: int
    inferred_edge_count: int
    disclaimer: str


class HealthResponse(BaseModel):
    status: str
    database: str
    version: str


class GraphGap(BaseModel):
    source_node_id: str
    target_node_id: str
    source_label: str
    target_label: str
    cooccurrence_count: int
    reason: str
    suggested_check: str


class GraphGapResponse(BaseModel):
    gaps: list[GraphGap]
    notice: str
