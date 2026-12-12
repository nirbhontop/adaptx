import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Icon } from "../components/Icons";
import { ScenarioWorkbench } from "../components/ScenarioWorkbench";
import {
  Button,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  SectionHeading,
} from "../components/ui";
import { api } from "../lib/api";
import { useApi, useDocumentTitle } from "../lib/hooks";
import { categoryLabel, formatDate } from "../lib/format";
import type {
  AnalysisAlternativesResponse,
  AnalysisOut,
  ComparisonResponse,
  ScenarioHistoryItem,
} from "../lib/types";

interface LabBundle {
  analysis: AnalysisOut;
  alternatives: AnalysisAlternativesResponse | null;
  scenarios: ScenarioHistoryItem[];
  comparisons: ComparisonResponse[];
}

async function loadLab(id: string): Promise<LabBundle> {
  const [analysis, alternatives, scenarios, comparisons] = await Promise.all([
    api.getAnalysis(id),
    api.analysisAlternatives(id).catch(() => null),
    api.listScenarios(id),
    api.listComparisons(id),
  ]);
  return { analysis, alternatives, scenarios, comparisons };
}

export default function ScenarioLab() {
  useDocumentTitle("Scenario laboratory");
  const [params, setParams] = useSearchParams();
  const list = useApi(() => api.listAnalyses(), []);
  const [selectedId, setSelectedId] = useState<string>("");

  useEffect(() => {
    const fromQuery = params.get("assessment");
    const items = list.data?.items ?? [];
    if (fromQuery && items.some((item) => item.id === fromQuery)) {
      setSelectedId(fromQuery);
      return;
    }
    if (!selectedId && items.length) {
      setSelectedId(items[0].id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [list.data, params]);

  const bundle = useApi(
    () => (selectedId ? loadLab(selectedId) : Promise.resolve(null)),
    [selectedId],
  );

  const quietRefresh = useCallback(async () => {
    if (!selectedId) return;
    try {
      const next = await loadLab(selectedId);
      bundle.setData(next);
    } catch {
      /* keep the visible result if a background refresh fails */
    }
  }, [selectedId, bundle]);

  const analyses = list.data?.items ?? [];

  function choose(id: string) {
    setSelectedId(id);
    const next = new URLSearchParams(params);
    next.set("assessment", id);
    setParams(next, { replace: true });
  }

  return (
    <div>
      <PageHeader
        eyebrow="Scenario laboratory"
        title="Scenario laboratory"
        description="Stress-test one assessment at a time with seeded Monte Carlo scenarios and Pareto comparisons across design alternatives. Outputs are demo estimates built from documented parameter directions, not forecasts."
        actions={
          selectedId ? (
            <Link to={`/assessments/${selectedId}?tab=scenarios`}>
              <Button variant="secondary" icon={<Icon name="folder" />}>
                Open in workspace
              </Button>
            </Link>
          ) : null
        }
      />

      {list.loading ? (
        <LoadingState label="Loading assessments" rows={4} />
      ) : list.error ? (
        <ErrorState message={list.error} onRetry={list.reload} />
      ) : analyses.length === 0 ? (
        <EmptyState
          icon="flask"
          title="No assessments to simulate"
          description="Create an assessment first. The laboratory inherits the intervention family and horizon from the saved assessment."
          action={
            <Link to="/assessments/new">
              <Button variant="primary" size="sm" icon={<Icon name="plus" />}>
                New assessment
              </Button>
            </Link>
          }
        />
      ) : (
        <>
          <section className="panel !p-3.5">
            <div className="grid gap-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
              <div>
                <label className="field-label" htmlFor="lab-assessment">
                  Assessment
                </label>
                <select
                  id="lab-assessment"
                  className="select"
                  value={selectedId}
                  onChange={(event) => choose(event.target.value)}
                >
                  {analyses.map((analysis) => (
                    <option key={analysis.id} value={analysis.id}>
                      {analysis.title} — {analysis.location}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-end">
                {bundle.data ? (
                  <p className="pb-2 text-[10.5px] leading-relaxed text-[var(--text-3)]">
                    {categoryLabel(bundle.data.analysis.intervention_type)} ·{" "}
                    {bundle.data.scenarios.length} scenario run
                    {bundle.data.scenarios.length === 1 ? "" : "s"} · evaluated{" "}
                    {formatDate(bundle.data.analysis.updated_at)}
                  </p>
                ) : null}
              </div>
            </div>
          </section>

          <div className="mt-4">
            {!selectedId || bundle.loading ? (
              <LoadingState label="Loading laboratory inputs" rows={6} />
            ) : bundle.error || !bundle.data ? (
              <ErrorState
                message={bundle.error ?? "This assessment could not be loaded."}
                onRetry={bundle.reload}
              />
            ) : !bundle.data.alternatives ? (
              <section className="panel">
                <SectionHeading
                  title="Scenario laboratory unavailable"
                  hint="No simulation family is attached to this assessment yet"
                />
                <p className="text-[12px] leading-relaxed text-[var(--text-2)]">
                  Confirm the intervention category in the assessment review panel
                  before running scenarios. Unclassified or unconfirmed assessments
                  are not silently mapped to another project family.
                </p>
                <Link to={`/assessments/${bundle.data.analysis.id}`}>
                  <Button size="sm" variant="secondary" className="mt-3" icon={<Icon name="arrowRight" />}>
                    Open assessment
                  </Button>
                </Link>
              </section>
            ) : (
              <div>
                <SectionHeading
                  title={bundle.data.analysis.title}
                  hint={bundle.data.analysis.location}
                />
                <ScenarioWorkbench
                  analysis={bundle.data.analysis}
                  alternatives={bundle.data.alternatives}
                  scenarios={bundle.data.scenarios}
                  comparisons={bundle.data.comparisons}
                  onChanged={quietRefresh}
                />
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
