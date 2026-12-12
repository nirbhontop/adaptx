import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "../components/Icons";
import {
  Badge,
  Button,
  DemoTag,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  StatTile,
} from "../components/ui";
import { useApi, useDocumentTitle } from "../lib/hooks";
import { api } from "../lib/api";
import {
  categoryForIntervention,
  categoryLabel,
  formatNPR,
  interventionLabel,
  statusLabel,
  statusTone,
  titleCase,
} from "../lib/format";

const CATEGORY_OPTIONS = [
  "forest",
  "flood",
  "urban",
  "roads",
  "hydro",
  "agriculture",
  "wetland",
  "solar",
];

export default function Assessments() {
  useDocumentTitle("Assessments");
  const { data, loading, error, reload } = useApi(() => api.listAnalyses(), []);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("all");
  const [status, setStatus] = useState("all");

  const analyses = data?.items ?? [];

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return analyses.filter((analysis) => {
      if (category !== "all" && categoryForIntervention(analysis.intervention_type) !== category) {
        return false;
      }
      if (status !== "all" && analysis.status !== status) return false;
      if (!term) return true;
      return (
        analysis.title.toLowerCase().includes(term) ||
        analysis.location.toLowerCase().includes(term) ||
        analysis.intervention_text.toLowerCase().includes(term)
      );
    });
  }, [analyses, category, status, search]);

  const counts = useMemo(() => {
    const analyzed = analyses.filter((analysis) => analysis.status === "analyzed").length;
    const pathways = analyses.reduce((total, analysis) => total + analysis.pathway_count, 0);
    const supported = analyses.reduce(
      (total, analysis) => total + analysis.supported_pathway_count,
      0,
    );
    return { analyzed, pathways, supported };
  }, [analyses]);

  if (loading) {
    return (
      <div>
        <PageHeader title="Assessments" description="Loading saved adaptation proposals." />
        <LoadingState label="Loading assessments" rows={5} />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div>
        <PageHeader title="Assessments" />
        <ErrorState message={error ?? "No assessment data returned."} onRetry={reload} />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        eyebrow="Proposal register"
        title="Assessments"
        description="Every adaptation proposal saved in this workspace, its evidence screening status and the pathways generated from the causal graph."
        actions={
          <Link to="/assessments/new">
            <Button variant="primary" icon={<Icon name="plus" />}>
              New assessment
            </Button>
          </Link>
        }
      />

      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <StatTile label="Total assessments" value={analyses.length} />
        <StatTile label="Analyzed" value={counts.analyzed} hint="Pathway discovery completed" />
        <StatTile label="Candidate pathways" value={counts.pathways} accent />
        <StatTile
          label="Supported links"
          value={counts.supported}
          hint="Pathways with documented support"
        />
      </div>

      <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-3)]">
            <Icon name="search" size={14} />
          </span>
          <input
            className="input !pl-8"
            placeholder="Search title, location or description"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="Search assessments"
          />
        </div>
        <select
          className="select sm:w-[190px]"
          value={category}
          onChange={(event) => setCategory(event.target.value)}
          aria-label="Filter by intervention family"
        >
          <option value="all">All intervention families</option>
          {CATEGORY_OPTIONS.map((value) => (
            <option key={value} value={value}>
              {categoryLabel(value)}
            </option>
          ))}
        </select>
        <select
          className="select sm:w-[150px]"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          aria-label="Filter by status"
        >
          <option value="all">All statuses</option>
          <option value="draft">Draft</option>
          <option value="analyzed">Analyzed</option>
        </select>
      </div>

      <div className="mt-3">
        {filtered.length === 0 ? (
          <EmptyState
            icon="folder"
            title={analyses.length === 0 ? "No assessments yet" : "No matching assessments"}
            description={
              analyses.length === 0
                ? "Describe an adaptation proposal and ADAPT-X will extract its structure, screen the evidence graph and simulate alternatives."
                : "Try a different search term or clear the filters."
            }
            action={
              analyses.length === 0 ? (
                <Link to="/assessments/new">
                  <Button variant="primary" size="sm" icon={<Icon name="plus" />}>
                    Create the first assessment
                  </Button>
                </Link>
              ) : (
                <Button
                  size="sm"
                  onClick={() => {
                    setSearch("");
                    setCategory("all");
                    setStatus("all");
                  }}
                >
                  Clear filters
                </Button>
              )
            }
          />
        ) : (
          <div className="card overflow-x-auto">
            <table className="table-base">
              <thead>
                <tr>
                  <th className="!pl-4">Assessment</th>
                  <th>Family</th>
                  <th>Budget</th>
                  <th>Horizon</th>
                  <th className="text-right">Pathways</th>
                  <th>Status</th>
                  <th className="!pr-4 text-right">Open</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((analysis) => {
                  const isDemo = Boolean(analysis.extraction_payload?.demo);
                  return (
                    <tr key={analysis.id}>
                      <td className="!pl-4">
                        <Link to={`/assessments/${analysis.id}`} className="group block max-w-[360px]">
                          <span className="flex items-center gap-2">
                            <span className="truncate font-medium group-hover:text-[var(--primary)]">
                              {analysis.title}
                            </span>
                            {isDemo ? <DemoTag /> : null}
                          </span>
                          <span className="mt-0.5 block truncate text-[11px] text-[var(--text-3)]">
                            {analysis.location}
                          </span>
                        </Link>
                      </td>
                      <td>
                        <span className="text-[11.5px] text-[var(--text-2)]">
                          {interventionLabel(analysis.intervention_type)}
                        </span>
                      </td>
                      <td className="num whitespace-nowrap text-[11.5px]">
                        {formatNPR(analysis.estimated_budget_npr)}
                      </td>
                      <td className="num text-[11.5px]">{analysis.time_horizon_years} yr</td>
                      <td className="num text-right text-[11.5px]">
                        {analysis.pathway_count}
                        <span className="text-[var(--text-3)]">
                          {" "}
                          / {analysis.supported_pathway_count}
                        </span>
                      </td>
                      <td>
                        <Badge tone={statusTone(analysis.status)}>{statusLabel(analysis.status)}</Badge>
                      </td>
                      <td className="!pr-4 text-right">
                        <Link
                          to={`/assessments/${analysis.id}`}
                          className="inline-flex h-6 w-6 items-center justify-center rounded text-[var(--text-3)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
                          aria-label={`Open ${analysis.title}`}
                        >
                          <Icon name="chevronRight" size={14} />
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <p className="mt-3 text-[10.5px] text-[var(--text-3)]">
        {filtered.length} of {analyses.length} assessments shown. Pathway column shows total /
        supported count. Budgets and horizons are proposal metadata, not model outputs.
      </p>
    </div>
  );
}
