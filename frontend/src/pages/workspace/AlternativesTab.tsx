import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "../../components/Icons";
import { ComparisonView } from "../../components/scenario";
import {
  Badge,
  Button,
  InfoNote,
  SectionHeading,
} from "../../components/ui";
import { api } from "../../lib/api";
import { formatDate, formatNumber } from "../../lib/format";
import type { ComparisonResponse } from "../../lib/types";
import type { WorkspaceBundle } from "./types";

export function AlternativesTab({
  data,
  onChanged,
}: {
  data: WorkspaceBundle;
  onChanged: () => void;
}) {
  const [comparison, setComparison] = useState<ComparisonResponse | null>(
    data.comparisons[0] ?? null,
  );
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setComparison(data.comparisons[0] ?? null);
  }, [data.analysis.id]);

  if (!data.alternatives) {
    return (
      <section className="panel">
        <SectionHeading
          title="Design alternatives unavailable"
          hint="No simulation family is attached to this assessment yet"
        />
        <p className="text-[12px] leading-relaxed text-[var(--text-2)]">
          Confirm the intervention category in the assessment review panel before
          simulation alternatives can be generated. An unclassified or unconfirmed
          assessment is not silently mapped to another project family.
        </p>
        <p className="mt-2 text-[11px] text-[var(--text-3)]">
          Current category: {data.analysis.intervention_type.replace(/_/g, " ")} · status:{" "}
          {data.analysis.status.replace(/_/g, " ")}.
        </p>
      </section>
    );
  }

  const alternatives = data.alternatives;

  async function compareAll() {
    if (!alternatives) return;
    setRunning(true);
    setError(null);
    try {
      const response = await api.compare(data.analysis.id, {
        analysis_id: data.analysis.id,
        alternatives: alternatives.alternatives.map((option) => option.key),
        area_ha: 800,
        years: Math.min(100, Math.max(1, data.analysis.time_horizon_years || 20)),
        iterations: 300,
        seed: 42,
        uncertainty_mode: "correlated",
      });
      setComparison(response);
      onChanged();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "The comparison could not be completed.",
      );
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-4">
      <section className="panel">
        <SectionHeading
          title={`Design alternatives · ${data.alternatives.category_label}`}
          hint="Parameter profiles shared across this intervention family. Compare them on the scenario tab or below."
          action={<Badge tone="amber">Demo profiles</Badge>}
        />
        <div className="grid gap-2.5 md:grid-cols-2">
          {data.alternatives.alternatives.map((option) => (
            <article
              key={option.key}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3.5"
            >
              <h3 className="text-[12.5px] font-semibold leading-snug">{option.label}</h3>
              <p className="mt-1 text-[11px] leading-relaxed text-[var(--text-2)]">
                {option.description}
              </p>
              <div className="mt-2 border-t border-[var(--border)] pt-2">
                <div className="eyebrow mb-1">Caveats</div>
                <ul className="space-y-1">
                  {option.caveats.map((caveat) => (
                    <li
                      key={caveat}
                      className="flex gap-1.5 text-[10px] leading-relaxed text-[var(--text-3)]"
                    >
                      <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                      {caveat}
                    </li>
                  ))}
                </ul>
              </div>
            </article>
          ))}
        </div>
        <p className="mt-3 text-[10px] leading-relaxed text-[var(--text-3)]">
          {data.alternatives.notice}
        </p>
      </section>

      <section className="panel">
        <SectionHeading
          title="Latest comparison"
          hint={
            comparison
              ? `${comparison.alternatives.length} alternatives · ${formatDate(
                  comparison.created_at,
                )}`
              : "No comparison has been run for this assessment"
          }
          action={
            <div className="flex gap-2">
              <Link to={`/scenario-lab?assessment=${data.analysis.id}`}>
                <Button size="sm" variant="secondary" icon={<Icon name="flask" />}>
                  Open scenario lab
                </Button>
              </Link>
              <Button
                size="sm"
                variant="primary"
                onClick={compareAll}
                loading={running}
                icon={<Icon name="layers" />}
              >
                {running ? "Comparing" : "Compare all"}
              </Button>
            </div>
          }
        />

        {error ? (
          <p className="mb-3 rounded-md border border-[color-mix(in_srgb,var(--danger)_30%,transparent)] bg-[var(--danger-soft)] px-3 py-2 text-[11.5px] text-[var(--danger)]">
            {error}
          </p>
        ) : null}

        {comparison ? (
          <ComparisonView comparison={comparison} />
        ) : (
          <div className="rounded-lg border border-dashed border-[var(--border-strong)] px-5 py-8 text-center">
            <p className="text-xs text-[var(--text-2)]">
              Compare all design alternatives with a seeded Monte Carlo run.
            </p>
            <p className="mt-1 text-[10.5px] text-[var(--text-3)]">
              300 draws · 800 ha · {formatNumber(data.analysis.time_horizon_years)} year horizon ·
              seed 42
            </p>
            <Button
              className="mt-3"
              size="sm"
              variant="primary"
              onClick={compareAll}
              loading={running}
            >
              Run comparison
            </Button>
          </div>
        )}
      </section>

      <InfoNote tone="neutral">
        Pareto efficiency here means no other alternative scores better on every objective under the
        demo parameter ranges. It does not mean the alternative is funded, feasible or socially
        preferred.
      </InfoNote>
    </div>
  );
}
