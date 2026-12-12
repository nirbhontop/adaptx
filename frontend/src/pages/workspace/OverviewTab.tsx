import { Link } from "react-router-dom";
import { Icon } from "../../components/Icons";
import NepalMap from "../../components/NepalMap";
import { ScoreBar } from "../../components/charts";
import { Badge, Button, InfoNote, KeyValue, SectionHeading } from "../../components/ui";
import {
  categoryLabel,
  formatDate,
  formatNPR,
  formatNumber,
  interventionLabel,
  riskTone,
  titleCase,
} from "../../lib/format";
import type { WorkspaceBundle, WorkspaceTab } from "./types";

export function OverviewTab({
  data,
  onTab,
}: {
  data: WorkspaceBundle;
  onTab: (tab: WorkspaceTab) => void;
}) {
  const { analysis, report, pathways, scenarios, alternatives } = data;
  const risk = report.risk;
  const research = report.research ?? null;
  const latestScenario = scenarios[0];
  const mapped =
    analysis.latitude !== null && analysis.longitude !== null
      ? [{ lat: analysis.latitude, lon: analysis.longitude }]
      : null;

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <div className="space-y-4">
        <section className="panel">
          <SectionHeading title="Proposal" hint="The intervention as submitted and reviewed" />
          <p className="whitespace-pre-line text-[13px] leading-relaxed text-[var(--text-2)]">
            {analysis.intervention_text}
          </p>

          {analysis.intended_benefits.length ? (
            <div className="mt-4">
              <div className="eyebrow mb-1.5">Intended benefits</div>
              <div className="flex flex-wrap gap-1.5">
                {analysis.intended_benefits.map((benefit) => (
                  <Badge key={benefit} tone="green">
                    {benefit}
                  </Badge>
                ))}
              </div>
            </div>
          ) : null}

          {analysis.affected_populations.length ? (
            <div className="mt-4">
              <div className="eyebrow mb-1.5">Affected populations</div>
              <div className="flex flex-wrap gap-1.5">
                {analysis.affected_populations.map((population) => (
                  <Badge key={population} tone="neutral">
                    {population}
                  </Badge>
                ))}
              </div>
            </div>
          ) : null}

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <div className="eyebrow mb-1.5">Ecosystems in scope</div>
              <div className="flex flex-wrap gap-1.5">
                {analysis.ecosystems.length ? (
                  analysis.ecosystems.map((ecosystem) => (
                    <Badge key={ecosystem} tone="neutral">
                      {ecosystem}
                    </Badge>
                  ))
                ) : (
                  <span className="text-[11px] text-[var(--text-3)]">Not extracted.</span>
                )}
              </div>
            </div>
            <div>
              <div className="eyebrow mb-1.5">Environmental variables</div>
              <div className="flex flex-wrap gap-1.5">
                {analysis.environmental_variables.length ? (
                  analysis.environmental_variables.map((variable) => (
                    <Badge key={variable} tone="blue">
                      {variable}
                    </Badge>
                  ))
                ) : (
                  <span className="text-[11px] text-[var(--text-3)]">Not extracted.</span>
                )}
              </div>
            </div>
          </div>
        </section>

        <section className="panel">
          <SectionHeading
            title="Why this screening looks the way it does"
            hint="Generated summary from persisted pathway records"
            action={
              <Button size="sm" variant="ghost" onClick={() => onTab("risk")} icon={<Icon name="arrowRight" />}>
                Full risk view
              </Button>
            }
          />
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={riskTone(risk.level)}>{risk.label}</Badge>
                <span className="num text-[11px] text-[var(--text-3)]">
                  screening index {risk.score.toFixed(1)}/100
                </span>
              </div>
              <h3 className="mt-2 text-[13.5px] font-semibold leading-snug">{risk.headline}</h3>
              <p className="mt-1 text-[12px] leading-relaxed text-[var(--text-2)]">{risk.narrative}</p>
            </div>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3 border-t border-[var(--border)] pt-3 sm:grid-cols-4">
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
              <div className="eyebrow">Verification</div>
              <div className="num mt-1 text-lg font-semibold text-[var(--warning)]">
                {risk.verification_pathways}
              </div>
            </div>
            <div>
              <div className="eyebrow">Coverage</div>
              <div className="num mt-1 text-lg font-semibold">{risk.evidence_coverage_pct.toFixed(0)}%</div>
            </div>
          </div>
          <div className="mt-3">
            <ScoreBar score={risk.score} />
          </div>
        </section>

        <section className="panel">
          <SectionHeading title="Assumptions recorded with this assessment" />
          {analysis.assumptions.length ? (
            <ul className="space-y-2">
              {analysis.assumptions.map((assumption, index) => (
                <li key={index} className="flex gap-2 text-[12px] leading-relaxed text-[var(--text-2)]">
                  <span className="num mt-0.5 w-4 shrink-0 text-[10px] text-[var(--text-3)]">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  {assumption}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-[var(--text-3)]">No assumptions recorded.</p>
          )}
        </section>
      </div>

      <div className="space-y-4">
        <section className="panel !p-4">
          <SectionHeading title="Location" hint={analysis.geo_scope || analysis.location} />
          {mapped ? (
            <NepalMap
              height={220}
              sites={[
                {
                  id: "analysis",
                  name: analysis.location.split(",")[0],
                  lat: mapped[0].lat,
                  lon: mapped[0].lon,
                  theme: analysis.intervention_type,
                  tone: "primary",
                },
              ]}
              selectedId="analysis"
              alwaysLabels
            />
          ) : (
            <div className="rounded-md border border-dashed border-[var(--border-strong)] px-4 py-8 text-center text-xs text-[var(--text-3)]">
              No coordinates were saved for this assessment.
            </div>
          )}
          <div className="mt-3 divide-y divide-[var(--border)]">
            <KeyValue label="Location" value={analysis.location} />
            <KeyValue label="Intervention type" value={interventionLabel(analysis.intervention_type)} />
            <KeyValue label="Simulation family" value={alternatives ? categoryLabel(alternatives.category) : "Not available — category needs review"} />
            <KeyValue label="Extraction mode" value={titleCase(analysis.extraction_mode)} />
            <KeyValue label="Last pathway run" value={formatDate(analysis.last_run_at)} />
          </div>
        </section>

        {research ? (
          <section className="panel">
            <SectionHeading
              title="Live evidence research"
              hint={`Retrieved ${formatDate(research.created_at)} · ${research.status.replace(/_/g, " ")}`}
            />
            <div className="grid grid-cols-3 gap-2">
              <div>
                <div className="eyebrow">Sources</div>
                <div className="num mt-1 text-base font-semibold">{research.sources.length}</div>
              </div>
              <div>
                <div className="eyebrow">Findings</div>
                <div className="num mt-1 text-base font-semibold">{research.evidence.length}</div>
              </div>
              <div>
                <div className="eyebrow">Relationships</div>
                <div className="num mt-1 text-base font-semibold">{research.relationships.length}</div>
              </div>
            </div>
            <div className="mt-3 space-y-1 text-[10.5px] leading-relaxed text-[var(--text-2)]">
              <p>
                Rainfall factor:{" "}
                {typeof research.simulation_inputs.rainfall_factor_suggested === "number"
                  ? research.simulation_inputs.rainfall_factor_suggested
                  : "engine default 1.0"}
              </p>
              {typeof research.climate.period === "string" ? (
                <p>Dataset coverage: {research.climate.period}</p>
              ) : null}
              {research.missing.length ? (
                <p className="text-[var(--text-3)]">
                  {research.missing.length} evidence gap(s) recorded.
                </p>
              ) : null}
            </div>
            <Link to={`/reports/${analysis.id}`}>
              <Button size="sm" variant="secondary" className="mt-3 w-full" icon={<Icon name="report" />}>
                Review sources in report
              </Button>
            </Link>
          </section>
        ) : null}

        <section className="panel">
          <SectionHeading title="Proposal metadata" hint="User-supplied plan figures" />
          <div className="grid grid-cols-2 gap-x-4 divide-y divide-[var(--border)]">
            <div className="py-2">
              <div className="eyebrow">Budget</div>
              <div className="num mt-1 text-sm font-medium">{formatNPR(analysis.estimated_budget_npr)}</div>
            </div>
            <div className="py-2">
              <div className="eyebrow">Implementation</div>
              <div className="num mt-1 text-sm font-medium">
                {analysis.implementation_duration_years
                  ? `${analysis.implementation_duration_years} years`
                  : "Not set"}
              </div>
            </div>
            <div className="py-2">
              <div className="eyebrow">Target population</div>
              <div className="num mt-1 text-sm font-medium">
                {analysis.target_population ? formatNumber(analysis.target_population) : "Not set"}
              </div>
            </div>
            <div className="py-2">
              <div className="eyebrow">Assessment horizon</div>
              <div className="num mt-1 text-sm font-medium">{analysis.time_horizon_years} years</div>
            </div>
          </div>
          <p className="mt-2 text-[10px] leading-relaxed text-[var(--text-3)]">
            These plan figures do not enter pathway scoring. They are metadata for reporting.
          </p>
        </section>

        <section className="panel">
          <SectionHeading
            title="Workspace links"
            hint={`${pathways.length} pathways · ${scenarios.length} scenario runs · ${report.evidence.length} cited sources`}
          />
          <div className="grid grid-cols-2 gap-2">
            <Button size="sm" onClick={() => onTab("pathways")} icon={<Icon name="graph" />}>
              Pathways
            </Button>
            <Button size="sm" onClick={() => onTab("scenarios")} icon={<Icon name="flask" />}>
              Scenarios
            </Button>
            <Button size="sm" onClick={() => onTab("evidence")} icon={<Icon name="book" />}>
              Evidence
            </Button>
            <Link to={`/reports/${analysis.id}`}>
              <Button size="sm" className="w-full" icon={<Icon name="report" />}>
                Report
              </Button>
            </Link>
          </div>
          {latestScenario ? (
            <div className="mt-3 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2">
              <div className="eyebrow">Latest scenario</div>
              <div className="mt-0.5 truncate text-[11.5px] font-medium">{latestScenario.scenario_label}</div>
              <div className="text-[10px] text-[var(--text-3)]">
                {formatDate(latestScenario.created_at)} · {latestScenario.indicators.length} indicators
              </div>
            </div>
          ) : null}
        </section>
      </div>
    </div>
  );
}

export function OverviewNotice() {
  return (
    <InfoNote tone="neutral">
      <strong className="font-semibold">How to read this workspace.</strong> Pathways are candidate
      causal chains from a curated graph. Classification reflects evidence attached to those links,
      not measured local outcomes. Scenario ranges are demo estimates unless replaced with local
      measurements.
    </InfoNote>
  );
}
