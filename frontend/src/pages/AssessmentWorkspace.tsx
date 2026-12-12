import { useCallback, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Icon } from "../components/Icons";
import {
  Badge,
  Button,
  ConfirmDialog,
  DemoTag,
  ErrorState,
  LoadingState,
  StatTile,
  Tabs,
} from "../components/ui";
import { api } from "../lib/api";
import { useApi, useDocumentTitle } from "../lib/hooks";
import {
  categoryLabel,
  formatDate,
  formatNumber,
  interventionLabel,
  relativeTime,
  riskTone,
  statusLabel,
  statusTone,
} from "../lib/format";
import type { PathwayOut } from "../lib/types";
import { AlternativesTab } from "./workspace/AlternativesTab";
import { PathwayDiagnosticsPanel } from "./workspace/DiagnosticsPanel";
import { EvidenceTab } from "./workspace/EvidenceTab";
import { OverviewTab } from "./workspace/OverviewTab";
import { PathwaysTab } from "./workspace/PathwaysTab";
import { ReportTab } from "./workspace/ReportTab";
import { RiskTab } from "./workspace/RiskTab";
import { ScenariosTab } from "./workspace/ScenariosTab";
import type { WorkspaceBundle, WorkspaceTab } from "./workspace/types";

const TABS: WorkspaceTab[] = [
  "overview",
  "pathways",
  "risk",
  "scenarios",
  "alternatives",
  "evidence",
  "report",
];

async function loadBundle(id: string): Promise<WorkspaceBundle> {
  const [analysis, pathways, scenarios, comparisons, alternatives, report] = await Promise.all([
    api.getAnalysis(id),
    api.listPathways(id),
    api.listScenarios(id),
    api.listComparisons(id),
    api.analysisAlternatives(id).catch(() => null),
    api.report(id),
  ]);
  return { analysis, pathways, scenarios, comparisons, alternatives, report };
}

export default function AssessmentWorkspace() {
  const { id = "" } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();

  const { data, loading, error, reload, setData } = useApi(
    () => loadBundle(id),
    [id],
  );
  useDocumentTitle(data?.analysis.title ?? "Assessment");

  const [tabParam, setTabParam] = useState<string>("overview");
  const activeTab: WorkspaceTab = TABS.includes(tabParam as WorkspaceTab)
    ? (tabParam as WorkspaceTab)
    : "overview";

  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [runNote, setRunNote] = useState<string | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const requestedTab = params.get("tab");
  const currentTab: WorkspaceTab =
    requestedTab && TABS.includes(requestedTab as WorkspaceTab)
      ? (requestedTab as WorkspaceTab)
      : activeTab;

  function goTab(tab: WorkspaceTab) {
    setTabParam(tab);
    const next = new URLSearchParams(params);
    next.set("tab", tab);
    setParams(next, { replace: true });
  }

  const quietRefresh = useCallback(async () => {
    try {
      const bundle = await loadBundle(id);
      setData(bundle);
    } catch {
      /* keep the previous bundle on a quiet refresh failure */
    }
  }, [id, setData]);

  async function runDiscovery() {
    setRunning(true);
    setRunError(null);
    setRunNote(null);
    try {
      const response = await api.runAnalysis(id);
      await quietRefresh();
      setRunNote(response.message || `Pathway discovery added ${response.pathways_created} pathways.`);
    } catch (cause) {
      setRunError(
        cause instanceof Error ? cause.message : "Pathway discovery could not be completed.",
      );
    } finally {
      setRunning(false);
    }
  }

  async function confirmDelete() {
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.deleteAnalysis(id);
      navigate("/assessments", { replace: true });
    } catch (cause) {
      setDeleteError(cause instanceof Error ? cause.message : "Could not delete this assessment.");
      setDeleting(false);
    }
  }

  function onPathwayReviewed(updated: PathwayOut) {
    if (!data) return;
    const pathways = data.pathways.map((pathway) =>
      pathway.id === updated.id ? updated : pathway,
    );
    setData({
      ...data,
      pathways,
      report: { ...data.report, pathways: data.report.pathways.map((p) => (p.id === updated.id ? updated : p)) },
    });
  }

  if (loading) {
    return (
      <div>
        <LoadingState label="Loading assessment workspace" rows={6} />
      </div>
    );
  }

  if (error || !data) {
    return (
      <ErrorState
        title="Assessment unavailable"
        message={error ?? "This assessment could not be loaded."}
        onRetry={reload}
      />
    );
  }

  const { analysis, report, pathways, scenarios, alternatives } = data;
  const risk = report.risk;
  const isDemo = Boolean(analysis.extraction_payload?.demo);

  const tabItems = [
    { id: "overview", label: "Overview" },
    { id: "pathways", label: "Causal pathways", count: pathways.length },
    { id: "risk", label: "Risk assessment" },
    { id: "scenarios", label: "Scenarios", count: scenarios.length },
    { id: "alternatives", label: "Alternatives", count: alternatives?.alternatives.length ?? 0 },
    { id: "evidence", label: "Evidence & sources", count: report.evidence.length },
    { id: "report", label: "Report" },
  ];

  return (
    <div>
      <nav className="mb-3 flex items-center gap-1.5 text-[11px] text-[var(--text-3)]">
        <Link to="/assessments" className="hover:text-[var(--text)]">
          Assessments
        </Link>
        <Icon name="chevronRight" size={10} />
        <span className="truncate text-[var(--text-2)]">{analysis.title}</span>
      </nav>

      <div className="mb-4 flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="eyebrow">{categoryLabel(analysis.intervention_type)}</span>
            <span className="text-[10px] text-[var(--text-3)]">·</span>
            <span className="text-[10.5px] text-[var(--text-3)]">{analysis.location}</span>
            {isDemo ? <DemoTag /> : null}
          </div>
          <h1 className="mt-1.5 text-[1.5rem] font-semibold leading-tight tracking-[-0.015em] sm:text-[1.7rem]">
            {analysis.title}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <Badge tone={statusTone(analysis.status)}>{statusLabel(analysis.status)}</Badge>
            <Badge tone={riskTone(risk.level)}>{risk.label} screening signal</Badge>
            <span className="text-[10.5px] text-[var(--text-3)]">
              Created {formatDate(analysis.created_at)} · updated {relativeTime(analysis.updated_at)}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            onClick={runDiscovery}
            loading={running}
            icon={<Icon name="refresh" />}
          >
            {running ? "Scanning graph" : "Run discovery"}
          </Button>
          <Button
            variant="secondary"
            onClick={() => goTab("scenarios")}
            icon={<Icon name="flask" />}
          >
            New scenario
          </Button>
          <Link to={`/reports/${analysis.id}`}>
            <Button variant="primary" icon={<Icon name="report" />}>
              Report
            </Button>
          </Link>
          <Button
            variant="ghost"
            className="!px-2"
            onClick={() => {
              setDeleteError(null);
              setDeleteOpen(true);
            }}
            aria-label="Delete assessment"
            title="Delete assessment"
          >
            <Icon name="trash" size={15} />
          </Button>
        </div>
      </div>

      {runError ? (
        <div className="mb-4">
          <ErrorState title="Discovery did not complete" message={runError} onRetry={runDiscovery} />
        </div>
      ) : null}
      {runNote ? (
        <div className="mb-4 rounded-md border border-[var(--primary-border)] bg-[var(--primary-soft)] px-3.5 py-2.5 text-[11.5px] text-[var(--primary)]">
          {runNote}
        </div>
      ) : null}

      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:grid-cols-5">
        <StatTile
          label="Pathways"
          value={pathways.length}
          hint={`${risk.supported_pathways} with documented support`}
          accent
        />
        <StatTile
          label="Verification needed"
          value={risk.verification_pathways}
          hint="Depend on inferred or partial links"
        />
        <StatTile
          label="Evidence coverage"
          value={`${risk.evidence_coverage_pct.toFixed(0)}%`}
          hint="Share of pathways with supported links"
        />
        <StatTile label="Scenario runs" value={scenarios.length} hint="Stored Monte Carlo runs" />
        <StatTile
          label="Target population"
          value={
            analysis.target_population ? formatNumber(analysis.target_population) : "Not set"
          }
          hint={`${interventionLabel(analysis.intervention_type)} · ${formatDate(analysis.last_run_at)}`}
        />
      </div>

      <div className="mt-4">
        <PathwayDiagnosticsPanel diagnostics={analysis.pathway_diagnostics} />
      </div>

      <div className="mt-4">
        <Tabs items={tabItems} value={currentTab} onChange={(value) => goTab(value as WorkspaceTab)} />
      </div>

      <div className="mt-4">
        {currentTab === "overview" ? <OverviewTab data={data} onTab={goTab} /> : null}
        {currentTab === "pathways" ? (
          <PathwaysTab
            pathways={pathways}
            onReviewed={onPathwayReviewed}
            onRun={runDiscovery}
            running={running}
          />
        ) : null}
        {currentTab === "risk" ? (
          <RiskTab data={data} onTab={goTab} onRun={runDiscovery} running={running} />
        ) : null}
        {currentTab === "scenarios" ? <ScenariosTab data={data} onChanged={quietRefresh} /> : null}
        {currentTab === "alternatives" ? (
          <AlternativesTab data={data} onChanged={quietRefresh} />
        ) : null}
        {currentTab === "evidence" ? <EvidenceTab data={data} /> : null}
        {currentTab === "report" ? <ReportTab data={data} /> : null}
      </div>

      <ConfirmDialog
        open={deleteOpen}
        title="Delete this assessment?"
        description={
          <>
            <p>
              This permanently removes <strong>{analysis.title}</strong>, its pathways, scenario
              runs and comparison history. Evidence documents are not deleted.
            </p>
            {deleteError ? <p className="mt-2 text-[var(--danger)]">{deleteError}</p> : null}
          </>
        }
        confirmLabel="Delete assessment"
        busy={deleting}
        onConfirm={confirmDelete}
        onCancel={() => setDeleteOpen(false)}
      />
    </div>
  );
}
