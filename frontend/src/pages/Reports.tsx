import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "../components/Icons";
import { ScoreBar } from "../components/charts";
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  StatTile,
} from "../components/ui";
import { api } from "../lib/api";
import { useApi, useDocumentTitle } from "../lib/hooks";
import {
  categoryLabel,
  formatDate,
  formatNPR,
  formatNumber,
  riskTone,
  titleCase,
} from "../lib/format";

export default function Reports() {
  useDocumentTitle("Reports");
  const { data, loading, error, reload } = useApi(() => api.reports(), []);
  const [search, setSearch] = useState("");

  const reports = data?.items ?? [];
  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return reports;
    return reports.filter(
      (report) =>
        report.title.toLowerCase().includes(term) ||
        report.location.toLowerCase().includes(term) ||
        report.intervention_type.toLowerCase().includes(term),
    );
  }, [reports, search]);

  const totals = useMemo(() => {
    const pathways = reports.reduce((total, report) => total + report.pathway_count, 0);
    const supported = reports.reduce((total, report) => total + report.supported_count, 0);
    const flagged = reports.filter(
      (report) => report.risk_level === "high" || report.risk_level === "critical",
    ).length;
    return { pathways, supported, flagged };
  }, [reports]);

  if (loading) {
    return (
      <div>
        <PageHeader title="Reports" description="Loading decision-support reports." />
        <LoadingState label="Loading reports" rows={5} />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div>
        <PageHeader title="Reports" />
        <ErrorState message={error ?? "No report data returned."} onRetry={reload} />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        eyebrow="Decision support"
        title="Reports"
        description="Report-ready summaries assembled from persisted pathway, evidence and scenario records. Open a report to review it and export a PDF through the browser print dialog."
        actions={
          <Link to="/assessments/new">
            <Button variant="primary" icon={<Icon name="plus" />}>
              New assessment
            </Button>
          </Link>
        }
      />

      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <StatTile label="Reports" value={reports.length} />
        <StatTile label="Pathways screened" value={totals.pathways} accent />
        <StatTile label="Supported links" value={totals.supported} />
        <StatTile
          label="High or critical"
          value={totals.flagged}
          hint="Screening signal, not probability"
        />
      </div>

      {reports.length === 0 ? (
        <div className="mt-4">
          <EmptyState
            icon="report"
            title="No reports available"
            description="Reports are generated from saved assessments. Create an assessment and run pathway discovery to populate one."
            action={
              <Link to="/assessments/new">
                <Button variant="primary" size="sm">
                  Create an assessment
                </Button>
              </Link>
            }
          />
        </div>
      ) : (
        <>
          <div className="relative mt-4">
            <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-3)]">
              <Icon name="search" size={14} />
            </span>
            <input
              className="input !pl-8"
              placeholder="Search reports by title, location or family"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              aria-label="Search reports"
            />
          </div>

          <div className="card mt-3 overflow-x-auto">
            <table className="table-base">
              <thead>
                <tr>
                  <th className="!pl-4">Report</th>
                  <th>Family</th>
                  <th>Risk signal</th>
                  <th>Top outcome</th>
                  <th>Pathways</th>
                  <th>Budget</th>
                  <th>Updated</th>
                  <th className="!pr-4 text-right">Open</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((report) => (
                  <tr key={report.analysis_id}>
                    <td className="!pl-4">
                      <Link to={`/reports/${report.analysis_id}`} className="group block max-w-[300px]">
                        <span className="block truncate text-[12px] font-medium group-hover:text-[var(--primary)]">
                          {report.title}
                        </span>
                        <span className="mt-0.5 block truncate text-[10.5px] text-[var(--text-3)]">
                          {report.location}
                        </span>
                      </Link>
                    </td>
                    <td className="text-[10.5px] text-[var(--text-2)]">
                      {categoryLabel(report.intervention_type)}
                    </td>
                    <td>
                      <div className="flex flex-col gap-1">
                        <Badge tone={riskTone(report.risk_level)}>
                          {titleCase(report.risk_level)}
                        </Badge>
                        <span className="text-[9.5px] text-[var(--text-3)]">
                          {report.pathway_count} pathways
                        </span>
                      </div>
                    </td>
                    <td className="max-w-[180px]">
                      <span className="line-clamp-2 text-[10.5px] leading-snug text-[var(--text-2)]">
                        {report.top_outcome ?? "No adverse outcome"}
                      </span>
                    </td>
                    <td>
                      <ScoreBar score={(report.supported_count / Math.max(1, report.pathway_count)) * 100} />
                    </td>
                    <td className="num whitespace-nowrap text-[10.5px]">
                      {formatNPR(report.estimated_budget_npr)}
                    </td>
                    <td className="whitespace-nowrap text-[10.5px] text-[var(--text-3)]">
                      {formatDate(report.last_run_at ?? report.created_at)}
                    </td>
                    <td className="!pr-4 text-right">
                      <Link
                        to={`/reports/${report.analysis_id}`}
                        className="inline-flex h-6 items-center gap-1 rounded px-1.5 text-[10.5px] font-medium text-[var(--primary)] hover:bg-[var(--surface-2)]"
                        aria-label={`Open report for ${report.title}`}
                      >
                        Open <Icon name="chevronRight" size={12} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {filtered.length === 0 ? (
              <div className="px-4 py-8 text-center text-xs text-[var(--text-3)]">
                No reports match "{search}".
              </div>
            ) : null}
          </div>
          <p className="mt-3 text-[10px] text-[var(--text-3)]">
            {filtered.length} of {reports.length} reports shown. Report content is generated live
            from the database; nothing is cached or invented. {formatNumber(reports.length)} saved
            assessments.
          </p>
        </>
      )}
    </div>
  );
}
