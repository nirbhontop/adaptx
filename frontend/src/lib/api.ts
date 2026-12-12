import type {
  AlternativesResponse,
  AnalysisAlternativesResponse,
  AnalysisCreate,
  AnalysisDraft,
  AnalysisExtractRequest,
  AnalysisListResponse,
  AnalysisOut,
  AnalysisRunResponse,
  AnalysisUpdate,
  AuthMeResponse,
  ComparisonRequest,
  ComparisonResponse,
  CounterfactualRequest,
  CounterfactualResponse,
  DashboardResponse,
  DocumentDetail,
  DocumentListResponse,
  GraphGapResponse,
  GraphNodeDetail,
  GraphResponse,
  PathwayOut,
  PathwayReviewUpdate,
  ReportListResponse,
  ReportResponse,
  ResearchApplyResponse,
  ResearchRun,
  ResearchStartRequest,
  ScenarioHistoryItem,
  ScenarioResponse,
  SimulationOptions,
  SystemStatus,
  ValidationImportResult,
  ValidationReviewOut,
  ValidationSummary,
} from "./types";

const BASE = "/api";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(message: string, status: number, detail = "") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function extractDetail(payload: unknown, status: number): string {
  if (payload && typeof payload === "object") {
    const record = payload as Record<string, unknown>;
    const detail = record.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      const parts = detail
        .map((item) => {
          if (item && typeof item === "object") {
            const entry = item as Record<string, unknown>;
            const location = Array.isArray(entry.loc) ? entry.loc.join(".") : "";
            const message = typeof entry.msg === "string" ? entry.msg : "";
            return [location, message].filter(Boolean).join(": ");
          }
          return String(item);
        })
        .filter(Boolean);
      if (parts.length) return parts.join("; ");
    }
  }
  return `Request failed (${status}).`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      credentials: "same-origin",
      ...init,
      headers: {
        ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError(
      "Cannot reach the ADAPT-X API. Confirm the backend is running on port 8000.",
      0,
    );
  }

  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    const detail = extractDetail(payload, response.status);
    if (response.status === 401 && !path.startsWith("/auth/login")) {
      window.dispatchEvent(new Event("adaptx-unauthorized"));
    }
    throw new ApiError(detail, response.status, detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

async function requestBlob(path: string): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, { credentials: "same-origin" });
  } catch {
    throw new ApiError(
      "Cannot reach the ADAPT-X API. Confirm the backend is running on port 8000.",
      0,
    );
  }
  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    throw new ApiError(extractDetail(payload, response.status), response.status);
  }
  return response.blob();
}

function query(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}

export const api = {
  authMe: () => request<AuthMeResponse>("/auth/me"),
  login: (username: string, password: string) =>
    request<AuthMeResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logout: () => request<AuthMeResponse>("/auth/logout", { method: "POST" }),

  systemStatus: () => request<SystemStatus>("/system/status"),
  dashboard: () => request<DashboardResponse>("/dashboard"),

  listAnalyses: () => request<AnalysisListResponse>("/analyses"),
  getAnalysis: (id: string) => request<AnalysisOut>(`/analyses/${id}`),
  createAnalysis: (payload: AnalysisCreate) =>
    request<AnalysisOut>("/analyses", { method: "POST", body: JSON.stringify(payload) }),
  updateAnalysis: (id: string, payload: AnalysisUpdate) =>
    request<AnalysisOut>(`/analyses/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteAnalysis: (id: string) => request<void>(`/analyses/${id}`, { method: "DELETE" }),
  extractDraft: (payload: AnalysisExtractRequest) =>
    request<AnalysisDraft>("/analyses/extract", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  runAnalysis: (id: string) =>
    request<AnalysisRunResponse>(`/analyses/${id}/run`, { method: "POST" }),

  listPathways: (analysisId: string) =>
    request<PathwayOut[]>(`/analyses/${analysisId}/pathways`),
  reviewPathway: (pathwayId: string, payload: PathwayReviewUpdate) =>
    request<PathwayOut>(`/analyses/pathways/${pathwayId}/review`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  listScenarios: (analysisId: string) =>
    request<ScenarioHistoryItem[]>(`/analyses/${analysisId}/scenarios`),
  simulate: (analysisId: string, options: SimulationOptions) =>
    request<ScenarioResponse>(`/analyses/${analysisId}/simulate`, {
      method: "POST",
      body: JSON.stringify(options),
    }),
  listComparisons: (analysisId: string) =>
    request<ComparisonResponse[]>(`/analyses/${analysisId}/comparisons`),
  compare: (analysisId: string, payload: ComparisonRequest) =>
    request<ComparisonResponse>(`/analyses/${analysisId}/compare`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listCounterfactuals: (analysisId: string) =>
    request<CounterfactualResponse[]>(`/analyses/${analysisId}/counterfactuals`),
  counterfactual: (analysisId: string, payload: CounterfactualRequest) =>
    request<CounterfactualResponse>(`/analyses/${analysisId}/counterfactuals`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  validation: (analysisId: string) =>
    request<ValidationSummary>(`/analyses/${analysisId}/validation`),
  downloadValidationExport: (analysisId: string) =>
    requestBlob(`/analyses/${analysisId}/validation/export`),
  importValidation: (analysisId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ValidationImportResult>(`/analyses/${analysisId}/validation/import`, {
      method: "POST",
      body: form,
    });
  },
  createValidationReview: (
    analysisId: string,
    payload: {
      pathway_id: string;
      reviewer: string;
      affiliation: string;
      decision: "supported" | "rejected" | "uncertain";
      confidence: number;
      notes: string;
    },
  ) =>
    request<ValidationReviewOut>(`/analyses/${analysisId}/validation/reviews`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteValidationReview: (analysisId: string, reviewId: string) =>
    request<{ deleted: boolean }>(
      `/analyses/${analysisId}/validation/reviews/${reviewId}`,
      { method: "DELETE" },
    ),

  listAlternatives: () => request<AlternativesResponse>("/simulations/alternatives"),
  analysisAlternatives: (analysisId: string) =>
    request<AnalysisAlternativesResponse>(`/analyses/${analysisId}/alternatives`),

  graph: (params: {
    node_type?: string;
    evidence_class?: string;
    include_inferred?: boolean;
    min_confidence?: number;
    search?: string;
  }) => request<GraphResponse>(`/graph${query(params)}`),
  graphNode: (nodeId: string) => request<GraphNodeDetail>(`/graph/nodes/${nodeId}`),
  graphGaps: (limit = 12) => request<GraphGapResponse>(`/graph/gaps${query({ limit })}`),

  documents: (params: { search?: string; source_type?: string; demo_only?: boolean } = {}) =>
    request<DocumentListResponse>(`/documents${query(params)}`),
  document: (id: string) => request<DocumentDetail>(`/documents/${id}`),
  deleteDocument: (id: string) => request<void>(`/documents/${id}`, { method: "DELETE" }),
  ingestDocument: (form: FormData) =>
    request<DocumentDetail>("/documents/ingest", { method: "POST", body: form }),

  reports: () => request<ReportListResponse>("/reports"),
  report: (analysisId: string) => request<ReportResponse>(`/reports/${analysisId}`),

  startResearch: (payload: ResearchStartRequest, wait = false) =>
    request<ResearchRun>(`/research${wait ? "?wait=true" : ""}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getResearch: (researchId: string) => request<ResearchRun>(`/research/${researchId}`),
  applyResearch: (
    researchId: string,
    options: {
      runPathways?: boolean;
      interventionType?: string;
      classificationConfirmed?: boolean;
    } = {},
  ) =>
    request<ResearchApplyResponse>(`/research/${researchId}/apply`, {
      method: "POST",
      body: JSON.stringify({
        run_pathways: options.runPathways ?? true,
        intervention_type: options.interventionType || undefined,
        classification_confirmed: options.classificationConfirmed ?? false,
      }),
    }),
  analysisResearch: (analysisId: string) =>
    request<ResearchRun>(`/analyses/${analysisId}/research`),
};

export type { ApiError as ApiErrorType };
