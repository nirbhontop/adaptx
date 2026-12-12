import { Link } from "react-router-dom";
import { Icon } from "../../components/Icons";
import { ScoreBar } from "../../components/charts";
import { Badge, Button, InfoNote, SectionHeading } from "../../components/ui";
import {
  classificationLabel,
  classificationTone,
  formatDate,
  formatDateTime,
  formatNPR,
  formatNumber,
  riskTone,
} from "../../lib/format";
import type { WorkspaceBundle } from "./types";

export function ReportTab({ data }: { data: WorkspaceBundle }) {
  const { report, analysis } = data;
  const risk = report.risk;

  return (
    <div className="space-y-4">
      <section className="panel">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="eyebrow">Decision-support report</div>
            <h2 className="mt-1 text-lg font-semibold leading-snug">{analysis.title}</h2>
            <p className="mt-1 text-[11.5px] text-[var(--text-3)]">
              {analysis.location} · generated {formatDateTime(report.generated_at)}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Badge tone={riskTone(risk.level)}>{risk.label} screening signal</Badge>
            <Link to={`/reports/${analysis.id}`}>
              <Button variant="primary" size="sm" icon={<Icon name="report" />}>
                Open full report
              </Button>
            </Link>
          </div>
        </div>

        <p className="mt-3 max-w-4xl text-[12.5px] leading-relaxed text-[var(--text-2)]">
          {risk.narrative}
        </p>

        <div className="mt-4 grid grid-cols-2 gap-3 border-t border-[var(--border)] pt-4 sm:grid-cols-5">
          <div>
            <div className="eyebrow">Screening index</div>
            <div className="num mt-1 text-lg font-semibold">{risk.score.toFixed(1)}</div>
          </div>
          <div>
            <div className="eyebrow">Pathways</div>
            <div className="num mt-1 text-lg font-semibold">{risk.total_pathways}</div>
          </div>
          <div>
            <div className="eyebrow">Supported</div>
            <div className="num mt-1 text-lg font-semibold text-[var(--positive)]">
              {risk.supported_pathways}
            </div>
          </div>
          <div>
            <div className="eyebrow">Evidence coverage</div>
            <div className="num mt-1 text-lg font-semibold">
              {risk.evidence_coverage_pct.toFixed(0)}%
            </div>
          </div>
          <div>
            <div className="eyebrow">Budget</div>
            <div className="num mt-1 text-sm font-semibold">
              {formatNPR(analysis.estimated_budget_npr)}
            </div>
          </div>
        </div>
      </section>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <section className="panel">
          <SectionHeading
            title="Highest-ranked pathways"
            hint={`Top ${Math.min(5, report.pathways.length)} of ${report.pathways.length} included in the report`}
            action={
              <Link to={`/assessments/${analysis.id}?tab=pathways`} className="link text-[11px]">
                All pathways
              </Link>
            }
          />
          {report.pathways.length === 0 ? (
            <p className="text-xs text-[var(--text-3)]">
              No pathways are available for this report yet.
            </p>
          ) : (
            <ol className="space-y-2">
              {report.pathways.slice(0, 5).map((pathway, index) => (
                <li
                  key={pathway.id}
                  className="rounded-md border border-[var(--border)] px-3 py-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-start gap-1.5">
                        <span className="num mt-0.5 text-[9.5px] text-[var(--text-3)]">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                        <span className="text-[11.5px] font-medium leading-snug">
                          {pathway.name}
                        </span>
                      </div>
                      <div className="mt-1 flex flex-wrap gap-1.5">
                        <Badge tone={classificationTone(pathway.classification)}>
                          {classificationLabel(pathway.classification)}
                        </Badge>
                        <span className="text-[10px] text-[var(--text-3)]">
                          {pathway.hops} hops · {pathway.edges.filter((edge) => edge.is_inferred).length}{" "}
                          inferred
                        </span>
                      </div>
                    </div>
                    <ScoreBar score={pathway.score} />
                  </div>
                </li>
              ))}
            </ol>
          )}

          {report.latest_scenario ? (
            <div className="mt-4 border-t border-[var(--border)] pt-3">
              <SectionHeading
                title="Latest scenario in the report"
                hint={`${report.latest_scenario.scenario_label} · ${formatDate(
                  report.latest_scenario.created_at,
                )}`}
              />
              <div className="grid gap-x-4 gap-y-1.5 sm:grid-cols-2">
                {report.latest_scenario.indicators.slice(0, 6).map((indicator) => (
                  <div
                    key={indicator.key}
                    className="flex items-baseline justify-between gap-2 text-[10.5px]"
                  >
                    <span className="truncate text-[var(--text-3)]">{indicator.label}</span>
                    <span className="num shrink-0 text-[var(--text-2)]">
                      {indicator.delta_median > 0 ? "+" : ""}
                      {formatNumber(indicator.delta_median, 2)} {indicator.unit}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </section>

        <div className="space-y-4">
          <section className="panel">
            <SectionHeading title="Evidence base" hint={`${report.evidence.length} cited sources`} />
            {report.evidence.length ? (
              <ul className="space-y-2">
                {report.evidence.slice(0, 5).map((item) => (
                  <li key={item.document_id} className="text-[11px] leading-relaxed">
                    <div className="font-medium">{item.title}</div>
                    <div className="text-[10px] text-[var(--text-3)]">
                      {item.authors[0] ?? "Unknown author"}
                      {item.year ? ` (${item.year})` : ""} · {item.cited_edges} cited edge
                      {item.cited_edges === 1 ? "" : "s"}
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-[var(--text-3)]">No cited sources recorded.</p>
            )}
            <Link
              to={`/assessments/${analysis.id}?tab=evidence`}
              className="link mt-3 inline-block text-[11px]"
            >
              View all cited evidence →
            </Link>
          </section>

          <section className="panel">
            <SectionHeading title="Assumptions" />
            <ul className="space-y-1.5 text-[11px] leading-relaxed text-[var(--text-2)]">
              {report.assumptions.map((item, index) => (
                <li key={index} className="flex gap-2">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--text-3)]" />
                  {item}
                </li>
              ))}
            </ul>
          </section>

          <section className="panel">
            <SectionHeading title="Limitations" />
            <ul className="space-y-1.5 text-[11px] leading-relaxed text-[var(--text-2)]">
              {report.limitations.map((item, index) => (
                <li key={index} className="flex gap-2">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                  {item}
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>

      <InfoNote tone="amber">
        The full report adds link-by-link evidence, scenario parameter tables and print-ready layout.
        PDF export uses your browser's print dialog from the report page.
      </InfoNote>
    </div>
  );
}
