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
    source_organization: str | None = None
    geographic_coverage: str | None = None
    data_type: str = "journal article"
    used_by_pathway_count: int = 0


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
    relationship_metadata: dict[str, Any] = Field(default_factory=dict)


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
    relationship_metadata: dict[str, Any] = Field(default_factory=dict)
    validation_status: str = "curated"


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
    intervention_type: str | None = Field(default=None, max_length=64)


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
    estimated_budget_npr: float | None = Field(default=None, ge=0)
    implementation_duration_years: int | None = Field(default=None, ge=1, le=100)
    target_population: int | None = Field(default=None, ge=0)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    assumptions: list[str]
    extraction_mode: str
    confidence: float = Field(ge=0.0, le=1.0)
    notes: list[str] = Field(default_factory=list)
    classification_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    classification_requires_review: bool = False
    classification_basis: list[str] = Field(default_factory=list)
    classification_ambiguity_flags: list[str] = Field(default_factory=list)
    supporting_activities: list[str] = Field(default_factory=list)
    classification_manual_override: bool = False
    classification_alternatives: list[dict[str, Any]] = Field(default_factory=list)
    classification_confirmed: bool = False


class AnalysisCreate(AnalysisDraft):
    intervention_text: str = Field(min_length=20, max_length=8000)


class AnalysisUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=512)
    intervention_text: str | None = Field(default=None, min_length=20, max_length=8000)
    intervention_type: str | None = Field(default=None, max_length=64)
    matched_intervention_node_id: str | None = Field(default=None, max_length=128)
    location: str | None = Field(default=None, max_length=256)
    intended_benefits: list[str] | None = None
    affected_populations: list[str] | None = None
    time_horizon_years: int | None = Field(default=None, ge=1, le=200)
    estimated_budget_npr: float | None = Field(default=None, ge=0)
    implementation_duration_years: int | None = Field(default=None, ge=1, le=100)
    target_population: int | None = Field(default=None, ge=0)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    assumptions: list[str] | None = None
    summary: str | None = Field(default=None, max_length=4000)
    classification_confirmed: bool | None = None
    classification_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    classification_notes: list[str] | None = None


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
    estimated_budget_npr: float | None = None
    implementation_duration_years: int | None = None
    target_population: int | None = None
    latitude: float | None = None
    longitude: float | None = None
    assumptions: list[str] = Field(default_factory=list)
    extraction_mode: str
    extraction_payload: dict[str, Any] = Field(default_factory=dict)
    classification_confidence: float = 0.0
    classification_requires_review: bool = False
    classification_ambiguity_flags: list[str] = Field(default_factory=list)
    supporting_activities: list[str] = Field(default_factory=list)
    research_run_id: str | None = None
    status: str
    summary: str
    created_at: datetime
    updated_at: datetime
    last_run_at: datetime | None = None
    pathway_count: int = 0
    supported_pathway_count: int = 0
    pathway_diagnostics: dict[str, Any] = Field(default_factory=dict)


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
    geo_class: str = "unstated"
    transferability_weight: float = 0.5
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
    geo_summary: dict[str, Any] = Field(default_factory=dict)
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
    value: float
    hint: str
    tone: str = "neutral"
    unit: str = ""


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
    analysis_id: str | None = None
    category: str = "unclassified"
    status: str = "reference"


class AssessmentRisk(BaseModel):
    analysis_id: str
    title: str
    location: str
    intervention_type: str
    level: str
    score: float
    top_outcome: str | None = None
    pathway_count: int
    supported_count: int


class DashboardSimulation(BaseModel):
    id: str
    analysis_id: str
    analysis_title: str
    scenario_label: str
    created_at: datetime
    iterations: int
    horizon_years: int


class DashboardResponse(BaseModel):
    metrics: list[DashboardMetric]
    recent_analyses: list[DashboardAnalysis]
    recent_discoveries: list[DashboardPathway]
    activity: list[DashboardActivity]
    nepal_sites: list[NepalSite]
    assessment_risks: list[AssessmentRisk] = Field(default_factory=list)
    recent_simulations: list[DashboardSimulation] = Field(default_factory=list)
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
    uncertainty_mode: Literal["correlated", "independent"] = "correlated"


class HistogramBin(BaseModel):
    x0: float
    x1: float
    count: int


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
    histogram: list[HistogramBin] = Field(default_factory=list)


class SensitivityItem(BaseModel):
    parameter: str
    label: str
    rank_correlation: float
    importance: float


class CorrelationPair(BaseModel):
    parameter_a: str
    parameter_b: str
    label_a: str
    label_b: str
    target_rho: float
    realized_rho: float
    group: str


class ScenarioResponse(BaseModel):
    id: str | None = None
    analysis_id: str
    scenario: str
    scenario_label: str
    indicators: list[IndicatorResult]
    sensitivity: list[SensitivityItem]
    parameter_summary: list[dict[str, Any]]
    correlations: list[CorrelationPair] = Field(default_factory=list)
    uncertainty_mode: str = "correlated"
    assumptions: list[str]
    limitations: list[str]
    provenance: dict[str, Any]
    created_at: datetime | None = None


class ComparisonRequest(BaseModel):
    analysis_id: str
    alternatives: list[str] | None = Field(default=None, min_length=2, max_length=8)
    area_ha: float = Field(default=1000.0, gt=0, le=1_000_000)
    years: int = Field(default=20, ge=1, le=100)
    iterations: int = Field(default=600, ge=100, le=5000)
    seed: int = Field(default=42, ge=0)
    uncertainty_mode: Literal["correlated", "independent"] = "correlated"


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


class ScenarioHistoryItem(BaseModel):
    id: str
    analysis_id: str
    name: str
    scenario: str
    scenario_label: str
    inputs: dict[str, Any] = Field(default_factory=dict)
    indicators: list[IndicatorResult] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    created_at: datetime


# ---------------------------------------------------------------------------
# Counterfactual comparison
# ---------------------------------------------------------------------------


class ClimatePresetInfo(BaseModel):
    key: str
    label: str
    rainfall_factor: float
    description: str


class CounterfactualRequest(BaseModel):
    analysis_id: str
    intervention: str | None = None
    alternatives: list[str] = Field(default_factory=list, max_length=6)
    climate_preset: Literal["current", "wet_extreme", "dry_extreme"] = "current"
    area_ha: float = Field(default=1000.0, gt=0, le=1_000_000)
    years: int = Field(default=20, ge=1, le=100)
    iterations: int = Field(default=500, ge=100, le=5000)
    seed: int = Field(default=42, ge=0)
    uncertainty_mode: Literal["correlated", "independent"] = "correlated"


class CounterfactualRow(BaseModel):
    key: str
    label: str
    kind: Literal["baseline", "proposed", "alternative"]
    climate_preset: str
    values: dict[str, float]
    uncertainty: dict[str, dict[str, float]] = Field(default_factory=dict)
    caveats: list[str] = Field(default_factory=list)


class CounterfactualResponse(BaseModel):
    id: str | None = None
    analysis_id: str
    category: str
    climate_preset: str
    climate_label: str
    rainfall_factor: float
    rows: list[CounterfactualRow]
    objective_labels: dict[str, str]
    baseline_note: str
    assumptions: list[str]
    created_at: datetime | None = None



# ---------------------------------------------------------------------------
# Risk and reporting
# ---------------------------------------------------------------------------


class RiskItem(BaseModel):
    pathway_id: str
    name: str
    outcome: str
    classification: str
    score: float
    likelihood: str
    evidence_gap_count: int
    review_status: str


class RiskSummary(BaseModel):
    analysis_id: str
    generated_at: datetime
    level: str
    label: str
    score: float = 0.0
    headline: str
    narrative: str
    total_pathways: int
    supported_pathways: int
    verification_pathways: int
    contradicted_pathways: int
    evidence_coverage_pct: float
    top_risks: list[RiskItem] = Field(default_factory=list)
    key_uncertainties: list[str] = Field(default_factory=list)
    recommended_checks: list[str] = Field(default_factory=list)
    scenario_note: str | None = None


class ReportSummary(BaseModel):
    analysis_id: str
    title: str
    intervention_type: str
    location: str
    status: str
    created_at: datetime
    last_run_at: datetime | None = None
    pathway_count: int
    supported_count: int
    risk_level: str
    top_outcome: str | None = None
    estimated_budget_npr: float | None = None
    target_population: int | None = None


class ReportListResponse(BaseModel):
    total: int
    items: list[ReportSummary]


class ReportEvidenceGroup(BaseModel):
    document_id: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    source_type: str
    geographic_coverage: str | None = None
    data_type: str = "journal article"
    cited_edges: int = 0
    used_by_pathway_count: int = 0


class ReportResponse(BaseModel):
    analysis: AnalysisOut
    generated_at: datetime
    risk: RiskSummary
    pathways: list[PathwayOut]
    evidence: list[ReportEvidenceGroup]
    research: dict[str, Any] | None = None
    latest_scenario: ScenarioHistoryItem | None = None
    latest_comparison: ComparisonResponse | None = None
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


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


# ---------------------------------------------------------------------------
# Independent validation
# ---------------------------------------------------------------------------


class ValidationReviewOut(ORMModel):
    id: str
    analysis_id: str
    pathway_id: str
    pathway_name: str = ""
    reviewer: str
    affiliation: str = ""
    decision: str
    confidence: int = 3
    notes: str = ""
    created_at: datetime


class ValidationReviewCreate(BaseModel):
    pathway_id: str
    reviewer: str = Field(min_length=1, max_length=160)
    affiliation: str = Field(default="", max_length=256)
    decision: Literal["supported", "rejected", "uncertain"]
    confidence: int = Field(default=3, ge=1, le=5)
    notes: str = Field(default="", max_length=4000)


class ValidationImportResult(BaseModel):
    imported: int
    updated: int
    skipped: int
    errors: list[str] = Field(default_factory=list)


class ValidationMetrics(BaseModel):
    total_pathways: int
    reviewed_pathways: int
    coverage_pct: float
    system_positive: int
    expert_positive: int
    expert_negative: int
    expert_uncertain: int
    true_positive: int
    false_positive: int
    true_negative: int
    false_negative: int
    precision: float | None = None
    recall: float | None = None
    f1: float | None = None
    false_positive_rate: float | None = None
    agreement_pct: float | None = None
    cohen_kappa: float | None = None
    fleiss_kappa: float | None = None
    reviewers: list[dict[str, Any]] = Field(default_factory=list)


class ValidationSummary(BaseModel):
    analysis_id: str
    generated_at: datetime
    has_reviews: bool
    metrics: ValidationMetrics | None = None
    reviews: list[ValidationReviewOut] = Field(default_factory=list)
    methodology_notes: list[str] = Field(default_factory=list)
    empty_state: str = ""


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=1, max_length=256)


class AuthUser(BaseModel):
    username: str
    role: Literal["admin", "analyst", "viewer"]
    display_name: str


class AuthMeResponse(BaseModel):
    auth_enabled: bool
    user: AuthUser | None = None
    permissions: dict[str, bool] = Field(default_factory=dict)



# ---------------------------------------------------------------------------
# Live evidence research
# ---------------------------------------------------------------------------


class ResearchStartRequest(BaseModel):
    description: str = Field(min_length=20, max_length=8000)
    location: str | None = Field(default=None, max_length=256)
    intervention_type: str | None = Field(default=None, max_length=64)
    time_horizon_years: int = Field(default=20, ge=1, le=200)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    use_llm: bool = True


class ResearchSource(BaseModel):
    id: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    url: str | None = None
    source_type: str
    source_class: str
    retrieval_date: datetime
    publication_date: str | None = None
    geographic_relevance: str = "unstated"
    temporal_coverage: str = "unstated"
    verification_status: str = "retrieved_not_independently_verified"
    abstract: str = ""
    dataset_id: str | None = None
    publisher: str | None = None


class ResearchEvidence(BaseModel):
    claim: str
    detail: str = ""
    source_name: str
    source_url: str | None = None
    source_class: str
    publication_date: str | None = None
    retrieval_date: datetime
    geographic_relevance: str = "unstated"
    temporal_coverage: str = "unstated"
    evidence_type: str = "observational"
    verification_status: str = "retrieved_not_independently_verified"
    confidence: float | None = None


class ResearchRelationship(BaseModel):
    subject: str
    target: str
    relation_type: str
    evidence_class: str
    confidence: float = Field(ge=0, le=1)
    excerpt: str
    source_id: str | None = None
    conditions: list[str] = Field(default_factory=list)
    geo_scope: str = "unstated"
    validation_status: str = "hypothesis"


class ResearchStage(BaseModel):
    key: str
    label: str
    status: Literal["pending", "running", "done", "failed", "skipped"] = "pending"
    detail: str = ""


class ResearchRunOut(BaseModel):
    id: str
    analysis_id: str | None = None
    status: str
    stage: str
    stages: list[ResearchStage] = Field(default_factory=list)
    request: dict[str, Any] = Field(default_factory=dict)
    draft: dict[str, Any] = Field(default_factory=dict)
    evidence: list[ResearchEvidence] = Field(default_factory=list)
    relationships: list[ResearchRelationship] = Field(default_factory=list)
    sources: list[ResearchSource] = Field(default_factory=list)
    climate: dict[str, Any] = Field(default_factory=dict)
    simulation_inputs: dict[str, Any] = Field(default_factory=dict)
    missing: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    failures: list[dict[str, Any]] = Field(default_factory=list)
    cache_hits: int = 0
    llm_mode: str = "deterministic-local"
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class ResearchApplyRequest(BaseModel):
    run_pathways: bool = True
    intervention_type: str | None = Field(default=None, max_length=64)
    classification_confirmed: bool = False


class ResearchApplyResponse(BaseModel):
    analysis_id: str
    research_run_id: str
    sources_linked: int
    relationships_linked: int
    pathways_created: int = 0
