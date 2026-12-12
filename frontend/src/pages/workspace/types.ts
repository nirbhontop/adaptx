import type {
  AnalysisAlternativesResponse,
  AnalysisOut,
  ComparisonResponse,
  PathwayOut,
  ReportResponse,
  ScenarioHistoryItem,
} from "../../lib/types";

export interface WorkspaceBundle {
  analysis: AnalysisOut;
  pathways: PathwayOut[];
  scenarios: ScenarioHistoryItem[];
  comparisons: ComparisonResponse[];
  alternatives: AnalysisAlternativesResponse | null;
  report: ReportResponse;
}

export type WorkspaceTab =
  | "overview"
  | "pathways"
  | "risk"
  | "scenarios"
  | "alternatives"
  | "evidence"
  | "report";
