import { Link } from "react-router-dom";
import { Icon } from "../../components/Icons";
import { ScoreBar } from "../../components/charts";
import {
  Badge,
  Button,
  EmptyState,
  InfoNote,
  ProgressBar,
  SectionHeading,
} from "../../components/ui";
import {
  classificationLabel,
  classificationTone,
  formatDate,
  riskTone,
  statusLabel,
  titleCase,
} from "../../lib/format";
import type { WorkspaceBundle, WorkspaceTab } from "./types";

export function RiskTab({
  data,
  onTab,
  onRun,
  running,
}: {
  data: WorkspaceBundle;
  onTab: (tab: WorkspaceTab) => void;
  onRun: () => void;
  running: boolean;
}) {
  const risk = data.report.risk;

  if (!data.pathways.length) {
    return (
      <EmptyState
        icon="graph"
        title="No risk screening yet"
        description="Risk is computed from generated pathways. Run pathway discovery to scan the curated graph, then return here for the screening summary."
        action={
          <Button variant="primary" onClick={onRun} loading={running} icon={<Icon name="refresh" />}>
            Run pathway discovery
          </Button>
        }
      />
    );
  }

  return (
    <div className="space-y-4">
      <section className="panel">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={riskTone(risk.level)}>{risk.label} screening signal</Badge>
              <span className="text-[11px] text-[var(--text-3)]">
                Generated {formatDate(risk.generated_at)}
              </span>
            </div>
            <h2 className="mt-2 text-lg font-semibold leading-snug tracking-[-0.01em]">
              {risk.headline}
            </h2>
            <p className="mt-2 max-w-3xl text-[12.5px] leading-relaxed text-[var(--text-2)]">
              {risk.narrative}
            </p>
          </div>
          <div className="shrink-0 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-4 py-3 text-center">
            <div className="eyebrow">Screening index</div>
            <div className="num mt-1.5 text-3xl font-semibold leading-none tracking-[-0.03em]">
              {risk.score.toFixed(1)}
            </div>
            <div className="mt-1 text-[10px] text-[var(--text-3)]">of 100 · ranking only</div>
            <div className="mt-2 w-36">
              <ProgressBar
                value={risk.score}
                tone={
                  risk.level === "high" || risk.level === "critical"
                    ? "red"
                    : risk.level === "moderate"
                      ? "amber"
                      : "green"
                }
                label={`Risk screening index ${risk.score.toFixed(1)} of 100`}
              />
            </div>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-3 border-t border-[var(--border)] pt-4 sm:grid-cols-5">
          <div>
            <div className="eyebrow">Pathways</div>
            <div className="num mt-1 text-xl font-semibold">{risk.total_pathways}</div>
          </div>
          <div>
            <div className="eyebrow">Supported</div>
            <div className="num mt-1 text-xl font-semibold text-[var(--positive)]">
              {risk.supported_pathways}
            </div>
          </div>
          <div>
            <div className="eyebrow">Verification</div>
            <div className="num mt-1 text-xl font-semibold text-[var(--warning)]">
              {risk.verification_pathways}
            </div>
          </div>
          <div>
            <div className="eyebrow">Contradicted</div>
            <div className="num mt-1 text-xl font-semibold text-[var(--danger)]">
              {risk.contradicted_pathways}
            </div>
          </div>
          <div>
            <div className="eyebrow">Coverage</div>
            <div className="num mt-1 text-xl font-semibold">
              {risk.evidence_coverage_pct.toFixed(0)}%
            </div>
          </div>
        </div>
      </section>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <section className="panel !p-0">
          <div className="px-4 pt-4">
            <SectionHeading
              title="Ranked consequence pathways"
              hint="Strongest candidate chains first. Select a row to open its evidence."
            />
          </div>
          <div className="mt-1 overflow-x-auto">
            <table className="table-base">
              <thead>
                <tr>
                  <th className="!pl-4">Outcome / pathway</th>
                  <th>Evidence</th>
                  <th>Review</th>
                  <th>Gaps</th>
                  <th className="!pr-4 text-right">Index</th>
                </tr>
              </thead>
              <tbody>
                {risk.top_risks.map((item) => (
                  <tr key={item.pathway_id}>
                    <td className="!pl-4">
                      <button
                        type="button"
                        onClick={() => onTab("pathways")}
                        className="group block max-w-[320px] text-left"
                      >
                        <span className="block truncate text-[12px] font-medium group-hover:text-[var(--primary)]">
                          {item.outcome}
                        </span>
                        <span className="mt-0.5 block truncate text-[10.5px] text-[var(--text-3)]">
                          {item.name}
                        </span>
                      </button>
                    </td>
                    <td>
                      <div className="flex flex-col gap-1">
                        <Badge tone={classificationTone(item.classification)}>
                          {classificationLabel(item.classification)}
                        </Badge>
                        <span className="text-[10px] text-[var(--text-3)]">{item.likelihood}</span>
                      </div>
                    </td>
                    <td>
                      <span className="text-[10.5px] text-[var(--text-2)]">
                        {statusLabel(item.review_status)}
                      </span>
                    </td>
                    <td className="num text-[11px] text-[var(--text-2)]">
                      {item.evidence_gap_count}
                    </td>
                    <td className="!pr-4 text-right">
                      <div className="flex justify-end">
                        <ScoreBar score={item.score} />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-[var(--border)] px-4 py-3">
            <Link to={`/assessments/${data.analysis.id}?tab=pathways`} className="link text-[11.5px]">
              Review all {risk.total_pathways} pathways and save reviewer notes →
            </Link>
          </div>
        </section>

        <div className="space-y-4">
          <section className="panel">
            <SectionHeading
              title="Key uncertainties"
              hint="Design conditions and evidence gaps attached to top pathways"
            />
            {risk.key_uncertainties.length ? (
              <ul className="space-y-2">
                {risk.key_uncertainties.map((item, index) => (
                  <li
                    key={index}
                    className="flex gap-2 text-[11.5px] leading-relaxed text-[var(--text-2)]"
                  >
                    <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                    {item}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-[var(--text-3)]">No uncertainties recorded.</p>
            )}
          </section>

          <section className="panel">
            <SectionHeading title="Recommended checks" hint="Next steps before relying on this screening" />
            <ol className="space-y-2">
              {risk.recommended_checks.map((item, index) => (
                <li
                  key={index}
                  className="flex gap-2 text-[11.5px] leading-relaxed text-[var(--text-2)]"
                >
                  <span className="num mt-0.5 w-4 shrink-0 text-[10px] text-[var(--text-3)]">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  {item}
                </li>
              ))}
            </ol>
          </section>

          {risk.scenario_note ? (
            <InfoNote tone="blue">{risk.scenario_note}</InfoNote>
          ) : null}
        </div>
      </div>

      <InfoNote tone="neutral">
        <strong className="font-semibold">Reading the index.</strong> The score is
        0.65 × strongest pathway index + 0.35 × share of supported pathways. It ranks screening
        concern within this graph. It is not a probability, an expected loss, or a substitute for
        site-specific assessment. Level labels:{" "}
        {["low", "moderate", "high", "critical"].map((value) => titleCase(value)).join(" · ")}.
      </InfoNote>
    </div>
  );
}
