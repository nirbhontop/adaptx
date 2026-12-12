/* Shared API contracts. Mirrors backend/app/schemas.py. */

export interface DocumentSummary {
  id: string;
  title: string;
  authors: string[];
  year: number | null;
  venue: string | null;
  doi: string | null;
  url: string | null;
  source_type: string;
  license: string | null;
  is_demo: boolean;
  ingestion_status: string;
  page_count: number | null;
  created_at: string;
  relationship_count: number;
  chunk_count: number;
  abstract_excerpt: string;
  extraction_mode: string;
  extraction_model: string | null;
  source_organization: string | null;
  geographic_coverage: string | null;
  data_type: string;
  used_by_pathway_count: number;
}

export interface ChunkOut {
  id: string;
  chunk_index: number;
  content: string;
  page: string | null;
  paragraph: number | null;
  embedding_model: string;
}

export interface RelationshipOut {
  id: string;
  source_node_id: string;
  target_node_id: string;
  source_label: string;
  target_label: string;
  relation_type: string;
  polarity: number;
  description: string;
  evidence_class: string;
  evidence_strength: string;
  confidence: number;
  document_id: string | null;
  document_title: string | null;
  doi: string | null;
  page_ref: string | null;
  excerpt: string;
  conditions: string[];
  geo_scope: string;
  temporal_scope: string;
  time_lag_years: number | null;
  contradicting_evidence: Record<string, unknown>[];
  is_inferred: boolean;
  is_demo: boolean;
}

export interface DocumentDetail extends DocumentSummary {
  abstract: string;
  access_url: string | null;
  chunks: ChunkOut[];
  relationships: RelationshipOut[];
}

export interface DocumentListResponse {
  total: number;
  items: DocumentSummary[];
}

export interface NodeOut {
  id: string;
  label: string;
  node_type: string;
  description: string;
  aliases: string[];
  geo_scope: string;
  is_adverse: boolean;
  relationship_count: number;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  relation_type: string;
  polarity: number;
  confidence: number;
  evidence_class: string;
  evidence_strength: string;
  label: string;
  geo_scope: string;
  time_lag_years: number | null;
  document_id: string | null;
  document_title: string | null;
  doi: string | null;
  page_ref: string | null;
  excerpt: string;
  conditions: string[];
  is_inferred: boolean;
  counterevidence_count: number;
  relationship_metadata?: Record<string, unknown>;
  validation_status?: string;
}

export interface GraphResponse {
  nodes: NodeOut[];
  edges: GraphEdge[];
  node_count: number;
  edge_count: number;
  filters: Record<string, unknown>;
  notice: string;
}

export interface GraphNodeDetail {
  node: NodeOut;
  incoming: RelationshipOut[];
  outgoing: RelationshipOut[];
}

export interface GraphGap {
  source_node_id: string;
  target_node_id: string;
  source_label: string;
  target_label: string;
  cooccurrence_count: number;
  reason: string;
  suggested_check: string;
}

export interface GraphGapResponse {
  gaps: GraphGap[];
  notice: string;
}

export interface AnalysisExtractRequest {
  intervention_text: string;
  location?: string | null;
  time_horizon_years?: number | null;
  objectives?: string[];
  intervention_type?: string | null;
}

export interface AnalysisDraft {
  title: string;
  intervention_type: string;
  matched_intervention_node_id: string | null;
  intended_benefits: string[];
  location: string;
  country: string;
  geo_scope: string;
  ecosystems: string[];
  environmental_variables: string[];
  affected_populations: string[];
  time_horizon_years: number;
  estimated_budget_npr: number | null;
  implementation_duration_years: number | null;
  target_population: number | null;
  latitude: number | null;
  longitude: number | null;
  assumptions: string[];
  extraction_mode: string;
  confidence: number;
  notes: string[];
  classification_confidence: number;
  classification_requires_review: boolean;
  classification_basis: string[];
  classification_ambiguity_flags: string[];
  supporting_activities: string[];
  classification_manual_override: boolean;
  classification_alternatives: { intervention_type: string; label: string; score: number; confidence: number }[];
  classification_confirmed: boolean;
}

export interface AnalysisCreate extends AnalysisDraft {
  intervention_text: string;
}

export interface AnalysisUpdate {
  title?: string;
  intervention_text?: string;
  intervention_type?: string;
  matched_intervention_node_id?: string | null;
  location?: string;
  intended_benefits?: string[];
  affected_populations?: string[];
  time_horizon_years?: number;
  estimated_budget_npr?: number | null;
  implementation_duration_years?: number | null;
  target_population?: number | null;
  latitude?: number | null;
  longitude?: number | null;
  assumptions?: string[];
  summary?: string;
  classification_confirmed?: boolean;
}

export interface PathwayDiagnosticsNode {
  id: string;
  label: string;
  node_type: string;
  outgoing_relationships: number;
  incoming_relationships: number;
  category_match: boolean;
}

export interface PathwayMechanismMatch {
  node_id: string;
  label: string;
  node_type: string;
  match_method: string;
  match_score: number;
  provenance_class: string;
  provenance_label: string;
  mapping_confidence: number;
  source_document_ids: string[];
  geo_applicability: {
    node_geo_scope: string;
    assessment_location: string;
    relevance: string;
  };
  total_outgoing_edges: number;
  supported_outgoing_edges: number;
  rejected_outgoing_edges: {
    edge_id: string;
    target_node_id: string;
    relation_type: string;
    reason: string;
  }[];
  candidate_relationships_examined: number;
  rejected_during_traversal: number;
  rejection_reasons: Record<string, number>;
  rejected_relationship_details?: {
    edge_id: string;
    target_node_id: string;
    relation_type: string;
    reason: string;
  }[];
  paths_enumerated: number;
  entry_excluded_reason?: string | null;
  unresolved_links: string[];
}

export interface PathwayMechanism {
  id: string;
  label: string;
  source_category: string | null;
  activity_type: string;
  activation: string;
  action: string;
  action_polarity: number;
  provenance_class: string;
  provenance_label: string;
  mapping_confidence: number;
  interpretation_only: boolean;
  source_document_ids: string[];
  rationale: string;
  conditions: string[];
  matched_nodes: PathwayMechanismMatch[];
  rejected_matches: {
    node_id: string;
    label: string;
    match_score: number;
    reason: string;
  }[];
  missing_evidence: string[];
  unresolved_links: string[];
}

export interface PathwayInterventionDecomposition {
  catalog_version?: number;
  original_intervention: {
    node_id: string | null;
    label: string | null;
    node_type: string | null;
  };
  mechanisms: PathwayMechanism[];
  matching_summary: Record<string, number>;
  notes: string[];
}

export interface PathwayTraversalStart {
  start_node_id: string;
  kind: string;
  mechanism_id: string | null;
  mechanism_label: string | null;
  mapping_class: string | null;
  mapping_confidence: number | null;
  outgoing_relationships: number;
  candidate_relationships_examined: number;
  evidence_supported_relationships: number;
  inferred_relationships: number;
  rejected_relationships: number;
  rejection_reasons: Record<string, number>;
  paths_enumerated: number;
  adverse_outcome_nodes_total: number;
  terminal_stop_reasons: Record<string, number>;
}

export interface PathwayDiagnostics {
  generated_at?: string;
  intervention_type?: string;
  location?: string;
  scenario_runs_note?: string;
  graph?: {
    nodes_total: number;
    relationships_total: number;
    causal_relationships_retained: number;
    filtered_relationships: Record<string, number>;
  };
  classification?: {
    compatible_category_terms: string[];
    relevant_start_nodes_count: number;
    relevant_start_nodes: {
      id: string;
      label: string;
      outgoing_relationships: number;
    }[];
    selected_start_node_id: string | null;
  };
  starting_node?: {
    id: string;
    label: string;
    node_type: string;
    description: string;
  };
  graph_related_nodes?: {
    count: number;
    sample: PathwayDiagnosticsNode[];
  };
  intervention_decomposition?: PathwayInterventionDecomposition;
  traversal?: {
    starting_node_outgoing_relationships: number;
    start_nodes_considered?: number;
    start_nodes_with_outgoing_relationships?: number;
    starts?: PathwayTraversalStart[];
    candidate_relationships_examined: number;
    evidence_supported_relationships: number;
    inferred_relationships: number;
    rejected_relationships: number;
    rejection_reasons: Record<string, number>;
    paths_enumerated: number;
    adverse_outcome_nodes_total: number;
    terminal_stop_reasons: Record<string, number>;
    parameters: {
      min_hops: number | null;
      max_hops: number | null;
      max_candidate_paths: number | null;
      minimum_edge_confidence: number;
    };
  };
  outcome?: {
    pathways_created: number;
    duplicate_candidate_paths_rejected?: number;
    evidence_coverage_note?: string;
    mechanism_mapping_note?: string;
    mechanism_mapping_summary?: Record<string, number>;
    why_no_pathway?: { code: string; message: string } | null;
    research_needs: string[];
  };
}

export interface AnalysisOut {
  id: string;
  title: string;
  intervention_text: string;
  intervention_type: string;
  matched_intervention_node_id: string | null;
  location: string;
  country: string;
  geo_scope: string;
  intended_benefits: string[];
  ecosystems: string[];
  environmental_variables: string[];
  affected_populations: string[];
  time_horizon_years: number;
  estimated_budget_npr: number | null;
  implementation_duration_years: number | null;
  target_population: number | null;
  latitude: number | null;
  longitude: number | null;
  assumptions: string[];
  extraction_mode: string;
  extraction_payload: Record<string, unknown>;
  classification_confidence: number;
  classification_requires_review: boolean;
  classification_ambiguity_flags: string[];
  supporting_activities: string[];
  research_run_id?: string | null;
  status: string;
  summary: string;
  created_at: string;
  updated_at: string;
  last_run_at: string | null;
  pathway_count: number;
  supported_pathway_count: number;
  pathway_diagnostics: PathwayDiagnostics;
}

export interface AnalysisListResponse {
  total: number;
  items: AnalysisOut[];
}

export interface AnalysisRunResponse {
  analysis: AnalysisOut;
  pathways_created: number;
  message: string;
  mode: string;
}

export interface PathwayNodeSnapshot {
  id: string;
  label: string;
  node_type: string;
  is_adverse: boolean;
}

export interface PathwayEdgeSnapshot {
  id: string;
  source: string;
  target: string;
  relation_type: string;
  polarity: number;
  confidence: number;
  evidence_class: string;
  evidence_strength: string;
  document_id: string | null;
  document_title: string | null;
  doi: string | null;
  page_ref: string | null;
  excerpt: string;
  geo_scope: string;
  geo_class: string;
  transferability_weight: number;
  conditions: string[];
  is_inferred: boolean;
  contradicting_evidence: Record<string, unknown>[];
}

export interface PathwayEntryMapping {
  is_interpretation: boolean;
  original_intervention_node_id: string;
  original_intervention_label: string;
  mechanism_id: string;
  mechanism_label: string;
  activity_type: string;
  mapping_class: string;
  mapping_label: string;
  mapping_confidence: number;
  source_document_ids: string[];
  geo_applicability: {
    node_geo_scope: string;
    assessment_location: string;
    relevance: string;
  };
  bridge_polarity: number;
  bridge_direction: string;
  matched_node_id: string;
  matched_node_label: string;
  conditions: string[];
  rationale: string;
}

export interface PathwayExplanation {
  classification?: string;
  classification_label?: string;
  classification_reason?: string;
  summary?: string;
  entry_mapping?: PathwayEntryMapping;
  entry_mapping_class?: string;
  [key: string]: unknown;
}

export interface PathwayOut {
  id: string;
  analysis_id: string;
  name: string;
  node_sequence: PathwayNodeSnapshot[];
  edge_ids: string[];
  hops: number;
  score: number;
  classification: string;
  factor_scores: Record<string, number>;
  explanation: PathwayExplanation;
  geo_summary: Record<string, unknown>;
  counterevidence: Record<string, unknown>[];
  unsupported_edges: string[];
  review_status: string;
  reviewer_note: string;
  created_at: string;
  edges: PathwayEdgeSnapshot[];
}

export interface PathwayReviewUpdate {
  review_status: "unreviewed" | "under_review" | "expert_validated" | "rejected";
  reviewer_note: string;
}

export interface DashboardMetric {
  key: string;
  label: string;
  value: number;
  hint: string;
  tone: string;
  unit: string;
}

export interface DashboardActivity {
  id: string;
  kind: string;
  title: string;
  detail: string;
  created_at: string;
  entity_id: string | null;
}

export interface DashboardAnalysis {
  id: string;
  title: string;
  intervention_type: string;
  location: string;
  status: string;
  created_at: string;
  pathway_count: number;
  supported_count: number;
}

export interface DashboardPathway {
  id: string;
  name: string;
  classification: string;
  score: number;
  analysis_id: string;
  analysis_title: string;
  created_at: string;
}

export interface NepalSite {
  id: string;
  name: string;
  lat: number;
  lon: number;
  theme: string;
  note: string;
  analysis_id: string | null;
  category: string;
  status: string;
}

export interface AssessmentRisk {
  analysis_id: string;
  title: string;
  location: string;
  intervention_type: string;
  level: string;
  score: number;
  top_outcome: string | null;
  pathway_count: number;
  supported_count: number;
}

export interface DashboardSimulation {
  id: string;
  analysis_id: string;
  analysis_title: string;
  scenario_label: string;
  created_at: string;
  iterations: number;
  horizon_years: number;
}

export interface DashboardResponse {
  metrics: DashboardMetric[];
  recent_analyses: DashboardAnalysis[];
  recent_discoveries: DashboardPathway[];
  activity: DashboardActivity[];
  nepal_sites: NepalSite[];
  assessment_risks: AssessmentRisk[];
  recent_simulations: DashboardSimulation[];
  data_notice: string;
  mode: Record<string, string>;
}

export interface SimulationOptions {
  alternative: string;
  rainfall_factor: number;
  area_ha: number;
  years: number;
  iterations: number;
  seed: number;
  parameter_overrides: Record<string, number>;
  uncertainty_mode: "correlated" | "independent";
}

export interface HistogramBin {
  x0: number;
  x1: number;
  count: number;
}

export interface IndicatorResult {
  key: string;
  label: string;
  unit: string;
  baseline_median: number;
  intervention_median: number;
  delta_median: number;
  delta_p05: number;
  delta_p95: number;
  provenance: string;
  direction_good: string;
  note: string;
  histogram: HistogramBin[];
}

export interface SensitivityItem {
  parameter: string;
  label: string;
  rank_correlation: number;
  importance: number;
}

export interface CorrelationPair {
  parameter_a: string;
  parameter_b: string;
  label_a: string;
  label_b: string;
  target_rho: number;
  realized_rho: number;
  group: string;
}

export interface ScenarioResponse {
  id: string | null;
  analysis_id: string;
  scenario: string;
  scenario_label: string;
  indicators: IndicatorResult[];
  sensitivity: SensitivityItem[];
  parameter_summary: ParameterSummaryItem[];
  correlations: CorrelationPair[];
  uncertainty_mode: string;
  assumptions: string[];
  limitations: string[];
  provenance: Record<string, unknown>;
  created_at: string | null;
}

export interface ComparisonRequest {
  analysis_id: string;
  alternatives?: string[];
  area_ha: number;
  years: number;
  iterations: number;
  seed: number;
  uncertainty_mode: "correlated" | "independent";
}

export interface AlternativeResult {
  key: string;
  label: string;
  description: string;
  objectives: Record<string, number>;
  uncertainty: Record<string, { median?: number; p05: number; p95: number }>;
  is_pareto_efficient: boolean;
  caveats: string[];
}

export interface ParameterSummaryItem {
  parameter: string;
  label: string;
  mode: number;
  range: [number, number];
  sample_median: number;
  sample_p05: number;
  sample_p95: number;
}

export interface ComparisonResponse {
  id: string | null;
  analysis_id: string;
  alternatives: AlternativeResult[];
  pareto_keys: string[];
  objective_labels: Record<string, string>;
  trade_off_summary: string;
  assumptions: string[];
  created_at: string | null;
}

export interface ScenarioHistoryItem {
  id: string;
  analysis_id: string;
  name: string;
  scenario: string;
  scenario_label: string;
  inputs: Record<string, unknown>;
  indicators: IndicatorResult[];
  assumptions: string[];
  created_at: string;
}

export interface AlternativeOption {
  key: string;
  label: string;
  description: string;
  category?: string;
  caveats: string[];
}

export interface AlternativeCategory {
  key: string;
  label: string;
  alternatives: string[];
}

export interface AlternativesResponse {
  alternatives: AlternativeOption[];
  categories: AlternativeCategory[];
  notice: string;
}

export interface AnalysisAlternativesResponse {
  analysis_id: string;
  category: string;
  category_label: string;
  alternatives: AlternativeOption[];
  notice: string;
}

export interface RiskItem {
  pathway_id: string;
  name: string;
  outcome: string;
  classification: string;
  score: number;
  likelihood: string;
  evidence_gap_count: number;
  review_status: string;
}

export interface RiskSummary {
  analysis_id: string;
  generated_at: string;
  level: string;
  label: string;
  score: number;
  headline: string;
  narrative: string;
  total_pathways: number;
  supported_pathways: number;
  verification_pathways: number;
  contradicted_pathways: number;
  evidence_coverage_pct: number;
  top_risks: RiskItem[];
  key_uncertainties: string[];
  recommended_checks: string[];
  scenario_note: string | null;
}

export interface ReportSummary {
  analysis_id: string;
  title: string;
  intervention_type: string;
  location: string;
  status: string;
  created_at: string;
  last_run_at: string | null;
  pathway_count: number;
  supported_count: number;
  risk_level: string;
  top_outcome: string | null;
  estimated_budget_npr: number | null;
  target_population: number | null;
}

export interface ReportListResponse {
  total: number;
  items: ReportSummary[];
}

export interface ReportEvidenceGroup {
  document_id: string;
  title: string;
  authors: string[];
  year: number | null;
  venue: string | null;
  doi: string | null;
  source_type: string;
  geographic_coverage: string | null;
  data_type: string;
  cited_edges: number;
  used_by_pathway_count: number;
}

export interface ReportResponse {
  analysis: AnalysisOut;
  generated_at: string;
  risk: RiskSummary;
  pathways: PathwayOut[];
  evidence: ReportEvidenceGroup[];
  research?: ResearchRun | null;
  latest_scenario: ScenarioHistoryItem | null;
  latest_comparison: ComparisonResponse | null;
  assumptions: string[];
  limitations: string[];
}

export interface SystemStatus {
  name: string;
  version: string;
  environment: string;
  llm_mode: string;
  llm_model: string | null;
  embedding_mode: string;
  embedding_model: string;
  database: string;
  demo_data_enabled: boolean;
  document_count: number;
  relationship_count: number;
  pathway_count: number;
  inferred_edge_count: number;
  disclaimer: string;
}

export interface HealthResponse {
  status: string;
  database: string;
  version: string;
}

// ---------------------------------------------------------------------------
// Counterfactual comparison
// ---------------------------------------------------------------------------

export type ClimatePreset = "current" | "wet_extreme" | "dry_extreme";

export interface CounterfactualRequest {
  analysis_id: string;
  intervention?: string | null;
  alternatives: string[];
  climate_preset: ClimatePreset;
  area_ha: number;
  years: number;
  iterations: number;
  seed: number;
  uncertainty_mode: "correlated" | "independent";
}

export interface CounterfactualRow {
  key: string;
  label: string;
  kind: "baseline" | "proposed" | "alternative";
  climate_preset: string;
  values: Record<string, number>;
  uncertainty: Record<string, { p05: number; p95: number }>;
  caveats: string[];
}

export interface CounterfactualResponse {
  id: string | null;
  analysis_id: string;
  category: string;
  climate_preset: string;
  climate_label: string;
  rainfall_factor: number;
  rows: CounterfactualRow[];
  objective_labels: Record<string, string>;
  baseline_note: string;
  assumptions: string[];
  created_at: string | null;
}

// ---------------------------------------------------------------------------
// Independent validation
// ---------------------------------------------------------------------------

export interface ValidationReviewOut {
  id: string;
  analysis_id: string;
  pathway_id: string;
  pathway_name: string;
  reviewer: string;
  affiliation: string;
  decision: "supported" | "rejected" | "uncertain" | string;
  confidence: number;
  notes: string;
  created_at: string;
}

export interface ValidationReviewerStat {
  reviewer: string;
  affiliation: string;
  reviews: number;
  supported: number;
  rejected: number;
  uncertain: number;
  system_agreement_pct: number | null;
}

export interface ValidationMetrics {
  total_pathways: number;
  reviewed_pathways: number;
  coverage_pct: number;
  system_positive: number;
  expert_positive: number;
  expert_negative: number;
  expert_uncertain: number;
  true_positive: number;
  false_positive: number;
  true_negative: number;
  false_negative: number;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  false_positive_rate: number | null;
  agreement_pct: number | null;
  cohen_kappa: number | null;
  fleiss_kappa: number | null;
  reviewers: ValidationReviewerStat[];
}

export interface ValidationSummary {
  analysis_id: string;
  generated_at: string;
  has_reviews: boolean;
  metrics: ValidationMetrics | null;
  reviews: ValidationReviewOut[];
  methodology_notes: string[];
  empty_state: string;
}

export interface ValidationImportResult {
  imported: number;
  updated: number;
  skipped: number;
  errors: string[];
}

// ---------------------------------------------------------------------------
// Authentication
// ---------------------------------------------------------------------------

export interface AuthUser {
  username: string;
  role: "admin" | "analyst" | "viewer";
  display_name: string;
}

export interface AuthMeResponse {
  auth_enabled: boolean;
  user: AuthUser | null;
  permissions: {
    can_read?: boolean;
    can_write?: boolean;
    can_delete?: boolean;
    can_manage?: boolean;
  };
}

// ---------------------------------------------------------------------------
// Live evidence research
// ---------------------------------------------------------------------------

export interface ResearchStage {
  key: string;
  label: string;
  status: "pending" | "running" | "done" | "failed" | "skipped";
  detail: string;
}

export interface ResearchSource {
  id: string;
  title: string;
  authors: string[];
  year: number | null;
  venue: string | null;
  doi: string | null;
  url: string | null;
  source_type: string;
  source_class: string;
  retrieval_date: string;
  publication_date: string | null;
  geographic_relevance: string;
  temporal_coverage: string;
  verification_status: string;
  abstract: string;
  dataset_id: string | null;
  publisher: string | null;
}

export interface ResearchEvidence {
  claim: string;
  detail: string;
  source_name: string;
  source_url: string | null;
  source_class: string;
  publication_date: string | null;
  retrieval_date: string;
  geographic_relevance: string;
  temporal_coverage: string;
  evidence_type: string;
  verification_status: string;
  confidence: number | null;
}

export interface ResearchRelationship {
  subject: string;
  target: string;
  relation_type: string;
  evidence_class: string;
  confidence: number;
  excerpt: string;
  source_id: string | null;
  conditions: string[];
  geo_scope: string;
  validation_status: string;
}

export interface ResearchRun {
  id: string;
  analysis_id: string | null;
  status: string;
  stage: string;
  stages: ResearchStage[];
  request: Record<string, unknown>;
  draft: Record<string, unknown>;
  evidence: ResearchEvidence[];
  relationships: ResearchRelationship[];
  sources: ResearchSource[];
  climate: Record<string, unknown>;
  simulation_inputs: Record<string, unknown>;
  missing: string[];
  notes: string[];
  failures: { stage: string; source: string; error: string; at: string }[];
  cache_hits: number;
  llm_mode: string;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface ResearchStartRequest {
  description: string;
  location?: string;
  intervention_type?: string;
  time_horizon_years?: number;
  latitude?: number;
  longitude?: number;
  use_llm?: boolean;
}

export interface ResearchApplyResponse {
  analysis_id: string;
  research_run_id: string;
  sources_linked: number;
  relationships_linked: number;
  pathways_created: number;
}
