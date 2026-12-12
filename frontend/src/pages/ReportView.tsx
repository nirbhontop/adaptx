import { Link, useParams } from "react-router-dom";
import { Icon } from "../components/Icons";
import {
  Badge,
  Button,
  ErrorState,
  InfoNote,
  LoadingState,
  SectionHeading,
} from "../components/ui";
import { api } from "../lib/api";
import { useApi, useDocumentTitle } from "../lib/hooks";
import {
  categoryLabel,
  classificationLabel,
  classificationTone,
  formatDate,
  formatDateTime,
  formatNPR,
  formatNumber,
  interventionLabel,
  riskTone,
  statusLabel,
  titleCase,
} from "../lib/format";

export default function ReportView() {
  const { id = "" } = useParams<{ id: string }>();
  const { data, loading, error, reload } = useApi(() => api.report(id), [id]);
  useDocumentTitle(data ? `Report · ${data.analysis.title}` : "Report");

  if (loading) {
    return <LoadingState label="Assembling report" rows={7} />;
  }

  if (error || !data) {
    return (
      <ErrorState
        title="Report unavailable"
        message={error ?? "This report could not be assembled."}
        onRetry={reload}
      />
    );
  }

  const { analysis, risk, pathways, evidence, research, latest_scenario, latest_comparison } = data;

  return (
    <div className="print-page">
      <div className="no-print mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Link to={`/assessments/${analysis.id}`}>
            <Button variant="secondary" size="sm" icon={<Icon name="arrowLeft" />}>
              Back to workspace
            </Button>
          </Link>
          <Link to="/reports">
            <Button variant="ghost" size="sm">
              All reports
            </Button>
          </Link>
        </div>
        <Button variant="primary" size="sm" onClick={() => window.print()} icon={<Icon name="print" />}>
          Print / save as PDF
        </Button>
      </div>

      <article className="card print-card p-6 sm:p-9">
        <header className="border-b border-[var(--border)] pb-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--text-2)]">
                ADAPT-X · Adaptation screening report
              </div>
              <h1 className="mt-2 max-w-2xl text-2xl font-semibold leading-tight tracking-[-0.02em]">
                {analysis.title}
              </h1>
              <p className="mt-1.5 text-xs text-[var(--text-2)]">
                {analysis.location} · {categoryLabel(analysis.intervention_type)} ·{" "}
                {interventionLabel(analysis.intervention_type)}
              </p>
            </div>
            <div className="text-right">
              <Badge tone={riskTone(risk.level)}>{risk.label} screening signal</Badge>
              <div className="mt-2 text-[10.5px] text-[var(--text-3)]">
                Generated {formatDateTime(data.generated_at)}
              </div>
              <div className="text-[10.5px] text-[var(--text-3)]">
                Assessment {statusLabel(analysis.status)} · created {formatDate(analysis.created_at)}
              </div>
            </div>
          </div>
        </header>

        <section className="mt-5">
          <SectionHeading title="Executive summary" />
          <p className="text-[12.5px] leading-relaxed text-[var(--text-2)]">{risk.narrative}</p>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-md border border-[var(--border)] px-3 py-2.5">
              <div className="eyebrow">Screening index</div>
              <div className="num mt-1 text-lg font-semibold">{risk.score.toFixed(1)}/100</div>
              <div className="text-[9.5px] text-[var(--text-3)]">ranking only</div>
            </div>
            <div className="rounded-md border border-[var(--border)] px-3 py-2.5">
              <div className="eyebrow">Pathways</div>
              <div className="num mt-1 text-lg font-semibold">{risk.total_pathways}</div>
              <div className="text-[9.5px] text-[var(--text-3)]">
                {risk.supported_pathways} supported
              </div>
            </div>
            <div className="rounded-md border border-[var(--border)] px-3 py-2.5">
              <div className="eyebrow">Evidence coverage</div>
              <div className="num mt-1 text-lg font-semibold">
                {risk.evidence_coverage_pct.toFixed(0)}%
              </div>
              <div className="text-[9.5px] text-[var(--text-3)]">
                {evidence.length} sources cited
              </div>
            </div>
            <div className="rounded-md border border-[var(--border)] px-3 py-2.5">
              <div className="eyebrow">Budget</div>
              <div className="num mt-1 text-sm font-semibold">
                {formatNPR(analysis.estimated_budget_npr)}
              </div>
              <div className="text-[9.5px] text-[var(--text-3)]">proposal metadata</div>
            </div>
          </div>
        </section>

        <section className="mt-6 print-break">
          <SectionHeading title="Proposal and metadata" />
          <p className="whitespace-pre-line text-[11.5px] leading-relaxed text-[var(--text-2)]">
            {analysis.intervention_text}
          </p>
          <div className="mt-3 grid grid-cols-2 gap-x-5 gap-y-2 text-[10.5px] sm:grid-cols-3">
            {[
              { label: "Location", value: analysis.location },
              { label: "Geo scope", value: analysis.geo_scope },
              { label: "Horizon", value: `${analysis.time_horizon_years} years` },
              {
                label: "Implementation duration",
                value: analysis.implementation_duration_years
                  ? `${analysis.implementation_duration_years} years`
                  : "Not set",
              },
              {
                label: "Target population",
                value: analysis.target_population
                  ? formatNumber(analysis.target_population)
                  : "Not set",
              },
              { label: "Extraction mode", value: titleCase(analysis.extraction_mode) },
            ].map((item) => (
              <div key={item.label} className="border-t border-[var(--border)] pt-1.5">
                <div className="text-[9px] uppercase tracking-[0.08em] text-[var(--text-3)]">
                  {item.label}
                </div>
                <div className="num mt-0.5 text-[11px]">{item.value}</div>
              </div>
            ))}
          </div>
          {analysis.intended_benefits.length ? (
            <div className="mt-3">
              <div className="eyebrow mb-1">Intended benefits</div>
              <p className="text-[10.5px] leading-relaxed text-[var(--text-2)]">
                {analysis.intended_benefits.join(" · ")}
              </p>
            </div>
          ) : null}
          {analysis.affected_populations.length ? (
            <div className="mt-2">
              <div className="eyebrow mb-1">Affected populations</div>
              <p className="text-[10.5px] leading-relaxed text-[var(--text-2)]">
                {analysis.affected_populations.join(" · ")}
              </p>
            </div>
          ) : null}
        </section>

        <section className="mt-6 print-break">
          <SectionHeading title="Risk screening" hint={risk.headline} />
          <div className="overflow-x-auto">
            <table className="table-base">
              <thead>
                <tr>
                  <th>Outcome</th>
                  <th>Pathway</th>
                  <th>Evidence</th>
                  <th className="text-right">Index</th>
                  <th className="text-right">Gaps</th>
                  <th>Review</th>
                </tr>
              </thead>
              <tbody>
                {risk.top_risks.map((item) => (
                  <tr key={item.pathway_id}>
                    <td className="text-[10.5px] font-medium">{item.outcome}</td>
                    <td className="max-w-[240px] text-[10px] text-[var(--text-2)]">{item.name}</td>
                    <td>
                      <Badge tone={classificationTone(item.classification)}>
                        {classificationLabel(item.classification)}
                      </Badge>
                    </td>
                    <td className="num text-right text-[10.5px]">{item.score.toFixed(1)}</td>
                    <td className="num text-right text-[10.5px]">{item.evidence_gap_count}</td>
                    <td className="text-[10px]">{statusLabel(item.review_status)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <div className="eyebrow mb-1">Key uncertainties</div>
              <ul className="space-y-1 text-[10px] leading-relaxed text-[var(--text-2)]">
                {risk.key_uncertainties.map((item, index) => (
                  <li key={index} className="flex gap-1.5">
                    <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                    {item}
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <div className="eyebrow mb-1">Recommended checks</div>
              <ul className="space-y-1 text-[10px] leading-relaxed text-[var(--text-2)]">
                {risk.recommended_checks.map((item, index) => (
                  <li key={index} className="flex gap-1.5">
                    <span className="num mt-0.5 w-3 shrink-0 text-[9px] text-[var(--text-3)]">
                      {index + 1}.
                    </span>
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        <section className="mt-6 print-break">
          <SectionHeading
            title="Causal pathways"
            hint={`${pathways.length} highest-ranked pathways included, ordered by composite index`}
          />
          {pathways.length === 0 ? (
            <p className="text-[11px] text-[var(--text-3)]">No pathways recorded.</p>
          ) : (
            <ol className="space-y-2.5">
              {pathways.map((pathway, index) => (
                <li key={pathway.id} className="rounded-md border border-[var(--border)] px-3 py-2.5">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-baseline gap-1.5">
                        <span className="num text-[9px] text-[var(--text-3)]">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                        <span className="text-[11px] font-semibold leading-snug">{pathway.name}</span>
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1">
                        {pathway.node_sequence.map((node, nodeIndex) => (
                          <span key={`${pathway.id}-${node.id}-${nodeIndex}`} className="flex items-center gap-1">
                            {nodeIndex > 0 ? (
                              <Icon name="chevronRight" size={8} className="text-[var(--text-3)]" />
                            ) : null}
                            <span
                              className={`text-[9.5px] ${
                                node.is_adverse ? "font-medium text-[var(--danger)]" : "text-[var(--text-2)]"
                              }`}
                            >
                              {node.label}
                            </span>
                          </span>
                        ))}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <Badge tone={classificationTone(pathway.classification)}>
                        {classificationLabel(pathway.classification)}
                      </Badge>
                      <span className="num text-[10.5px] font-semibold">
                        {pathway.score.toFixed(1)}
                      </span>
                    </div>
                  </div>
                  {pathway.edges.some((edge) => edge.is_inferred) ? (
                    <div className="mt-1 text-[9px] text-[var(--warning)]">
                      Contains {pathway.edges.filter((edge) => edge.is_inferred).length} inferred
                      bridge(s) requiring verification.
                    </div>
                  ) : null}
                  <div className="mt-1 text-[9px] text-[var(--text-3)]">
                    {pathway.edges
                      .filter((edge) => edge.document_title)
                      .slice(0, 4)
                      .map((edge) => edge.document_title)
                      .join(" · ") || "No document citations on this chain."}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>

        <section className="mt-6 print-break">
          <SectionHeading
            title="Evidence base"
            hint={`${evidence.length} documents cited by pathway links`}
          />
          <table className="table-base">
            <thead>
              <tr>
                <th>Source</th>
                <th>Type</th>
                <th>Coverage</th>
                <th className="text-right">Edges</th>
                <th>DOI</th>
              </tr>
            </thead>
            <tbody>
              {evidence.map((item) => (
                <tr key={item.document_id}>
                  <td className="max-w-[360px]">
                    <div className="text-[10.5px] font-medium leading-snug">{item.title}</div>
                    <div className="text-[9px] text-[var(--text-3)]">
                      {item.authors.slice(0, 3).join(", ")}
                      {item.year ? ` (${item.year})` : ""}
                    </div>
                  </td>
                  <td className="text-[9.5px]">{item.data_type}</td>
                  <td className="text-[9.5px]">{item.geographic_coverage ?? "Not stated"}</td>
                  <td className="num text-right text-[9.5px]">{item.cited_edges}</td>
                  <td className="text-[9px]">{item.doi ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        {research ? (
          <section className="mt-6 print-break">
            <SectionHeading
              title="Live research and evidence"
              hint={`Run ${research.id} · ${research.status.replace(/_/g, " ")} · retrieved ${formatDateTime(research.created_at)}`}
            />
            <div className="grid gap-3 sm:grid-cols-4">
              <div className="rounded-md border border-[var(--border)] px-3 py-2">
                <div className="eyebrow">Sources</div>
                <div className="num mt-1 text-base font-semibold">{research.sources.length}</div>
              </div>
              <div className="rounded-md border border-[var(--border)] px-3 py-2">
                <div className="eyebrow">Evidence statements</div>
                <div className="num mt-1 text-base font-semibold">{research.evidence.length}</div>
              </div>
              <div className="rounded-md border border-[var(--border)] px-3 py-2">
                <div className="eyebrow">Relationships</div>
                <div className="num mt-1 text-base font-semibold">
                  {research.relationships.length}
                </div>
              </div>
              <div className="rounded-md border border-[var(--border)] px-3 py-2">
                <div className="eyebrow">Annual precipitation</div>
                <div className="num mt-1 text-base font-semibold">
                  {typeof research.climate.annual_precip_mm === "number"
                    ? `${research.climate.annual_precip_mm} mm`
                    : "not retrieved"}
                </div>
              </div>
            </div>

            <div className="mt-4">
              <div className="eyebrow mb-1">Geographic and climate context</div>
              <p className="text-[10px] leading-relaxed text-[var(--text-2)]">
                {String(
                  research.draft.geocoded_display_name ??
                    analysis.location,
                )}
                {typeof research.climate.period === "string"
                  ? ` · dataset coverage ${research.climate.period}`
                  : ""}
                {typeof research.climate.source === "string"
                  ? ` · ${research.climate.source}`
                  : ""}
              </p>
              {typeof research.simulation_inputs.formula === "string" ? (
                <p className="mt-1 text-[9.5px] leading-relaxed text-[var(--text-3)]">
                  Simulation rainfall factor:{" "}
                  {typeof research.simulation_inputs.rainfall_factor_suggested === "number"
                    ? research.simulation_inputs.rainfall_factor_suggested
                    : "default 1.0"}{" "}
                  · {research.simulation_inputs.formula}
                </p>
              ) : null}
            </div>

            <div className="mt-4">
              <div className="eyebrow mb-1">Retrieved sources</div>
              <table className="table-base">
                <thead>
                  <tr>
                    <th>Source</th>
                    <th>Type</th>
                    <th>Published</th>
                    <th>Retrieved</th>
                    <th>Coverage</th>
                  </tr>
                </thead>
                <tbody>
                  {research.sources.map((source) => (
                    <tr key={source.id}>
                      <td className="max-w-[320px]">
                        {source.url ? (
                          <a
                            className="text-[10.5px] font-medium leading-snug underline decoration-dotted"
                            href={source.url}
                            target="_blank"
                            rel="noreferrer"
                          >
                            {source.title}
                          </a>
                        ) : (
                          <span className="text-[10.5px] font-medium leading-snug">
                            {source.title}
                          </span>
                        )}
                        <div className="text-[9px] text-[var(--text-3)]">
                          {source.authors.slice(0, 3).join(", ")}
                          {source.venue ? ` · ${source.venue}` : ""}
                        </div>
                      </td>
                      <td className="text-[9.5px]">{titleCase(source.source_type.replace(/_/g, " "))}</td>
                      <td className="text-[9.5px]">
                        {source.publication_date ? formatDate(source.publication_date) : "not stated"}
                      </td>
                      <td className="text-[9.5px]">{formatDate(source.retrieval_date)}</td>
                      <td className="max-w-[200px] text-[9px]">{source.temporal_coverage}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="mt-4 grid gap-5 sm:grid-cols-2">
              <div>
                <div className="eyebrow mb-1">Evidence-backed findings</div>
                <ul className="space-y-1.5 text-[10px] leading-relaxed text-[var(--text-2)]">
                  {research.evidence.slice(0, 10).map((item, index) => (
                    <li key={index} className="flex gap-1.5">
                      <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--primary)]" />
                      <span>
                        {item.claim}
                        <span className="block text-[9px] text-[var(--text-3)]">
                          {item.source_name} · {item.evidence_type.replace(/_/g, " ")} ·{" "}
                          {item.temporal_coverage}
                        </span>
                      </span>
                    </li>
                  ))}
                  {!research.evidence.length ? (
                    <li className="text-[var(--text-3)]">No evidence statements retrieved.</li>
                  ) : null}
                </ul>
              </div>
              <div>
                <div className="eyebrow mb-1">Evidence-backed relationships</div>
                <ul className="space-y-1.5 text-[10px] leading-relaxed text-[var(--text-2)]">
                  {research.relationships.slice(0, 10).map((item, index) => (
                    <li key={index}>
                      <span className="font-medium">{item.subject}</span>{" "}
                      {item.relation_type} <span className="font-medium">{item.target}</span>
                      <span className="block text-[9px] text-[var(--text-3)]">
                        {item.validation_status.replace(/_/g, " ")} · confidence{" "}
                        {Math.round(item.confidence * 100)}%
                      </span>
                    </li>
                  ))}
                  {!research.relationships.length ? (
                    <li className="text-[var(--text-3)]">
                      No directional relationships extracted from retrieved evidence.
                    </li>
                  ) : null}
                </ul>
              </div>
            </div>

            {research.missing.length || research.notes.length || research.failures.length ? (
              <div className="mt-4 grid gap-5 sm:grid-cols-2">
                <div>
                  <div className="eyebrow mb-1">Missing evidence and assumptions</div>
                  <ul className="space-y-1 text-[9.5px] leading-relaxed text-[var(--text-2)]">
                    {research.missing.map((item) => (
                      <li key={item}>Missing: {item}</li>
                    ))}
                    {research.notes.slice(0, 5).map((note, index) => (
                      <li key={`note-${index}`}>{note}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <div className="eyebrow mb-1">Retrieval limitations</div>
                  <ul className="space-y-1 text-[9.5px] leading-relaxed text-[var(--text-2)]">
                    {research.failures.length ? (
                      research.failures.map((failure, index) => (
                        <li key={index}>
                          {failure.stage} · {failure.source} — {failure.error}
                        </li>
                      ))
                    ) : (
                      <li>No retrieval failures were recorded for this run.</li>
                    )}
                    <li>
                      Sources were retrieved, not independently replicated. Verification status is
                      recorded per source.
                    </li>
                  </ul>
                </div>
              </div>
            ) : null}
          </section>
        ) : null}

        {latest_scenario ? (
          <section className="mt-6 print-break">
            <SectionHeading
              title="Latest scenario"
              hint={`${latest_scenario.scenario_label} · ${formatDateTime(latest_scenario.created_at)}`}
            />
            <table className="table-base">
              <thead>
                <tr>
                  <th>Indicator</th>
                  <th className="text-right">Baseline</th>
                  <th className="text-right">Intervention</th>
                  <th className="text-right">Delta median</th>
                  <th className="text-right">p05 – p95</th>
                  <th>Unit</th>
                </tr>
              </thead>
              <tbody>
                {latest_scenario.indicators.map((indicator) => (
                  <tr key={indicator.key}>
                    <td className="text-[10.5px]">{indicator.label}</td>
                    <td className="num text-right text-[10px]">
                      {formatNumber(indicator.baseline_median, 2)}
                    </td>
                    <td className="num text-right text-[10px]">
                      {formatNumber(indicator.intervention_median, 2)}
                    </td>
                    <td className="num text-right text-[10px] font-medium">
                      {indicator.delta_median > 0 ? "+" : ""}
                      {formatNumber(indicator.delta_median, 2)}
                    </td>
                    <td className="num text-right text-[9.5px] text-[var(--text-2)]">
                      {formatNumber(indicator.delta_p05, 2)} – {formatNumber(indicator.delta_p95, 2)}
                    </td>
                    <td className="text-[9.5px]">{indicator.unit}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-[9px] leading-relaxed text-[var(--text-3)]">
              Scenario values are seeded Monte Carlo demo estimates. They do not enter pathway
              classification.
            </p>
          </section>
        ) : null}

        {latest_comparison ? (
          <section className="mt-6 print-break">
            <SectionHeading
              title="Alternative comparison"
              hint={latest_comparison.trade_off_summary}
            />
            <table className="table-base">
              <thead>
                <tr>
                  <th>Alternative</th>
                  {Object.keys(latest_comparison.objective_labels).map((key) => (
                    <th key={key} className="text-right">
                      {latest_comparison.objective_labels[key]}
                    </th>
                  ))}
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {latest_comparison.alternatives.map((alternative) => (
                  <tr key={alternative.key}>
                    <td className="text-[10.5px]">{alternative.label}</td>
                    {Object.keys(latest_comparison.objective_labels).map((key) => (
                      <td key={key} className="num text-right text-[10px]">
                        {formatNumber(alternative.objectives[key], 2)}
                      </td>
                    ))}
                    <td className="text-[9.5px]">
                      {alternative.is_pareto_efficient ? "Pareto efficient" : "Dominated"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        ) : null}

        <section className="mt-6 print-break">
          <div className="grid gap-5 sm:grid-cols-2">
            <div>
              <SectionHeading title="Assumptions" />
              <ul className="space-y-1.5 text-[10px] leading-relaxed text-[var(--text-2)]">
                {data.assumptions.map((item, index) => (
                  <li key={index} className="flex gap-1.5">
                    <span className="num mt-0.5 text-[9px] text-[var(--text-3)]">{index + 1}.</span>
                    {item}
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <SectionHeading title="Limitations" />
              <ul className="space-y-1.5 text-[10px] leading-relaxed text-[var(--text-2)]">
                {data.limitations.map((item, index) => (
                  <li key={index} className="flex gap-1.5">
                    <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <div className="mt-4">
            <InfoNote tone="neutral">
              ADAPT-X produces candidate consequence pathways and demo scenario estimates for
              screening. Scores are ranking indices, not probabilities. Outcomes require expert
              review and site-specific evidence before informing policy, procurement or investment.
            </InfoNote>
          </div>

          <div className="mt-4 border-t border-[var(--border)] pt-2 text-[9px] text-[var(--text-3)]">
            Report generated {formatDateTime(data.generated_at)} · ADAPT-X 1.0.0 · {evidence.length}{" "}
            evidence sources · {pathways.length} pathways included · assessment {analysis.id}
          </div>
        </section>
      </article>
    </div>
  );
}
