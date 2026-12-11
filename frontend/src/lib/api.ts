import type {
  AlternativesResponse,
  AnalysisCreate,
  AnalysisDraft,
  AnalysisListResponse,
  AnalysisOut,
  AnalysisRunResponse,
  ComparisonResponse,
  DashboardResponse,
  DocumentDetail,
  DocumentListResponse,
  GraphGapResponse,
  GraphNodeDetail,
  GraphResponse,
  PathwayOut,
  RagResponse,
  ScenarioResponse,
  SimulationOptions,
  SystemStatus,
} from "./types";

const BASE = "/api";

class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...init?.headers,
    },
    ...init,
  });
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const payload = await response.json();
      if (typeof payload.detail === "string") detail = payload.detail;
      else if (Array.isArray(payload.detail)) {
        detail = payload.detail
          .map((item: { msg?: string }) => item.msg)
          .filter(Boolean)
          .join("; ");
      }
    } catch {
      /* keep default */
    }
    throw new ApiError(detail, response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  dashboard: () => request<DashboardResponse>("/dashboard"),
  systemStatus: () => request<SystemStatus>("/system/status"),

  documents: (params?: { search?: string; sourceType?: string }) => {
    const query = new URLSearchParams();
    if (params?.search) query.set("search", params.search);
    if (params?.sourceType) query.set("source_type", params.sourceType);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return request<DocumentListResponse>(`/documents${suffix}`);
  },
  document: (id: string) => request<DocumentDetail>(`/documents/${id}`),
  ingestDocument: (form: FormData) =>
    request<DocumentDetail>("/documents/ingest", { method: "POST", body: form }),
  deleteDocument: (id: string) =>
    request<void>(`/documents/${id}`, { method: "DELETE" }),

  graph: (params?: {
    nodeType?: string;
    evidenceClass?: string;
    includeInferred?: boolean;
    minConfidence?: number;
    search?: string;
  }) => {
    const query = new URLSearchParams();
    if (params?.nodeType) query.set("node_type", params.nodeType);
    if (params?.evidenceClass) query.set("evidence_class", params.evidenceClass);
    query.set("include_inferred", String(params?.includeInferred ?? true));
    if (params?.minConfidence) query.set("min_confidence", String(params.minConfidence));
    if (params?.search) query.set("search", params.search);
    return request<GraphResponse>(`/graph?${query.toString()}`);
  },
  graphNode: (id: string) => request<GraphNodeDetail>(`/graph/nodes/${id}`),
  graphGaps: () => request<GraphGapResponse>("/graph/gaps"),

  analyses: () => request<AnalysisListResponse>("/analyses"),
  analysis: (id: string) => request<AnalysisOut>(`/analyses/${id}`),
  extractAnalysis: (body: {
    intervention_text: string;
    location?: string | null;
    time_horizon_years?: number;
    objectives?: string[];
  }) =>
    request<AnalysisDraft>("/analyses/extract", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  createAnalysis: (body: AnalysisCreate) =>
    request<AnalysisOut>("/analyses", { method: "POST", body: JSON.stringify(body) }),
  runAnalysis: (id: string) =>
    request<AnalysisRunResponse>(`/analyses/${id}/run`, { method: "POST" }),
  pathways: (id: string) => request<PathwayOut[]>(`/analyses/${id}/pathways`),
  reviewPathway: (pathwayId: string, body: { review_status: string; reviewer_note: string }) =>
    request<PathwayOut>(`/analyses/pathways/${pathwayId}/review`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  rag: (body: { query: string; top_k?: number; document_ids?: string[] }) =>
    request<RagResponse>("/rag/query", { method: "POST", body: JSON.stringify(body) }),

  alternatives: () => request<AlternativesResponse>("/simulations/alternatives"),
  simulate: (analysisId: string, options: SimulationOptions) =>
    request<ScenarioResponse>(`/analyses/${analysisId}/simulate`, {
      method: "POST",
      body: JSON.stringify(options),
    }),
  compare: (analysisId: string, body: Record<string, unknown>) =>
    request<ComparisonResponse>(`/analyses/${analysisId}/compare`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

export { ApiError };
