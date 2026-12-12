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
  assumptions: string[];
  extraction_mode: string;
  confidence: number;
  notes: string[];
}

export interface AnalysisCreate extends AnalysisDraft {
  intervention_text: string;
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
  assumptions: string[];
  extraction_mode: string;
  extraction_payload: Record<string, unknown>;
  status: string;
  summary: string;
  created_at: string;
  updated_at: string;
  last_run_at: string | null;
  pathway_count: number;
  supported_pathway_count: number;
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
  conditions: string[];
  is_inferred: boolean;
  contradicting_evidence: Record<string, unknown>[];
}

export interface PathwayOut {
  id: string;
  analysis_id: string;
  name: string;
  node_sequence: Record<string, unknown>[];
  edge_ids: string[];
  hops: number;
  score: number;
  classification: string;
  factor_scores: Record<string, number>;
  explanation: Record<string, unknown>;
  counterevidence: Record<string, unknown>[];
  unsupported_edges: string[];
  review_status: string;
  reviewer_note: string;
  created_at: string;
  edges: PathwayEdgeSnapshot[];
}

export interface RagCitation {
  chunk_id: string;
  document_id: string;
  document_title: string;
  authors: string[];
  year: number | null;
  doi: string | null;
  page: string | null;
  excerpt: string;
  score: number;
}

export interface RagResponse {
  answer: string;
  mode: string;
  citations: RagCitation[];
  caveat: string;
  provider_model: string | null;
}

export interface DashboardMetric {
  key: string;
  label: string;
  value: number;
  hint: string;
  tone: string;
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
}

export interface DashboardResponse {
  metrics: DashboardMetric[];
  recent_analyses: DashboardAnalysis[];
  recent_discoveries: DashboardPathway[];
  activity: DashboardActivity[];
  nepal_sites: NepalSite[];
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
}

export interface SensitivityItem {
  parameter: string;
  label: string;
  rank_correlation: number;
  importance: number;
}

export interface ScenarioResponse {
  id: string | null;
  analysis_id: string;
  scenario: string;
  scenario_label: string;
  indicators: IndicatorResult[];
  sensitivity: SensitivityItem[];
  parameter_summary: Record<string, unknown>[];
  assumptions: string[];
  limitations: string[];
  provenance: Record<string, unknown>;
  created_at: string | null;
}

export interface AlternativeResult {
  key: string;
  label: string;
  description: string;
  objectives: Record<string, number>;
  uncertainty: Record<string, Record<string, number>>;
  is_pareto_efficient: boolean;
  caveats: string[];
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

export interface AlternativeSummary {
  key: string;
  label: string;
  description: string;
  caveats: string[];
}

export interface AlternativesResponse {
  alternatives: AlternativeSummary[];
  notice: string;
}
