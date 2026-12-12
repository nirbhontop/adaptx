import { DeltaRange, Histogram, ParetoChart, SensitivityBars } from "./charts";
import { Badge, SectionHeading } from "./ui";
import type {
  AlternativeResult,
  ComparisonResponse,
  IndicatorResult,
  ParameterSummaryItem,
  ScenarioResponse,
  SensitivityItem,
} from "../lib/types";
import { directionIsGood, formatNumber, signed, titleCase } from "../lib/format";

export function IndicatorCard({ indicator }: { indicator: IndicatorResult }) {
  const good = directionIsGood(indicator.delta_median, indicator.direction_good);
  const tone = indicator.delta_median === 0 ? "neutral" : good ? "green" : "red";
  const directionLabel =
    indicator.direction_good === "higher" ? "Higher is better" : "Lower is better";
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3.5">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-[11.5px] font-semibold leading-snug">{indicator.label}</div>
          <div className="mt-0.5 text-[10px] text-[var(--text-3)]">
            {directionLabel} · {indicator.unit}
          </div>
        </div>
        <Badge tone={tone}>
          {indicator.delta_median > 0 ? "+" : ""}
          {formatNumber(indicator.delta_median, 2)}
        </Badge>
      </div>
      <div className="mt-3">
        <DeltaRange indicator={indicator} />
      </div>
      <div className="num mt-1 flex justify-between text-[9.5px] text-[var(--text-3)]">
        <span>p05 {signed(indicator.delta_p05, 2)}</span>
        <span>median {signed(indicator.delta_median, 2)}</span>
        <span>p95 {signed(indicator.delta_p95, 2)}</span>
      </div>
      <details className="mt-2 group">
        <summary className="cursor-pointer list-none text-[10px] font-medium text-[var(--text-3)] hover:text-[var(--text-2)]">
          Distribution detail
        </summary>
        <div className="mt-2">
          <Histogram bins={indicator.histogram} label={`${indicator.label} histogram`} />
        </div>
      </details>
      <p className="mt-2 text-[9.5px] leading-relaxed text-[var(--text-3)]">
        {indicator.provenance}
      </p>
    </div>
  );
}

export function IndicatorGrid({ indicators }: { indicators: IndicatorResult[] }) {
  return (
    <div className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-3">
      {indicators.map((indicator) => (
        <IndicatorCard key={indicator.key} indicator={indicator} />
      ))}
    </div>
  );
}

export function ParameterTable({ items }: { items: ParameterSummaryItem[] }) {
  if (!items.length) return null;
  return (
    <div className="overflow-x-auto">
      <table className="table-base">
        <thead>
          <tr>
            <th>Parameter</th>
            <th className="text-right">Input range</th>
            <th className="text-right">Sampled median</th>
            <th className="text-right">p05 – p95</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.parameter}>
              <td className="text-[11.5px]">{item.label}</td>
              <td className="num text-right text-[11px] text-[var(--text-2)]">
                {formatNumber(item.range[0], 1)} – {formatNumber(item.range[1], 1)}
              </td>
              <td className="num text-right text-[11px]">{formatNumber(item.sample_median, 2)}</td>
              <td className="num text-right text-[11px] text-[var(--text-3)]">
                {formatNumber(item.sample_p05, 1)} – {formatNumber(item.sample_p95, 1)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SensitivityPanel({ items }: { items: SensitivityItem[] }) {
  return (
    <div>
      <SectionHeading
        title="Sensitivity"
        hint="Spearman rank correlation between each input and the weighted composite indicator"
      />
      <SensitivityBars items={items} />
      <p className="mt-2 text-[10px] leading-relaxed text-[var(--text-3)]">
        Positive bars push the composite up; amber bars pull it down. Correlations describe this
        demo parameterisation only.
      </p>
    </div>
  );
}

export function ScenarioResults({ scenario }: { scenario: ScenarioResponse }) {
  return (
    <div className="space-y-4">
      <div>
        <SectionHeading
          title={scenario.scenario_label}
          hint={`${formatNumber((scenario.provenance.iterations as number) ?? 0)} draws · seed ${
            scenario.provenance.seed ?? "—"
          } · ${(scenario.provenance.data_status as string) ?? "demo ranges"}`}
          action={<Badge tone="amber">Demo estimates</Badge>}
        />
        <IndicatorGrid indicators={scenario.indicators} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-[var(--border)] p-3.5">
          <SensitivityPanel items={scenario.sensitivity} />
        </div>
        <div className="rounded-lg border border-[var(--border)] p-3.5">
          <SectionHeading title="Sampled parameters" hint="Triangular input ranges and realised draws" />
          <ParameterTable items={scenario.parameter_summary} />
        </div>
      </div>

      <div className="grid gap-3 lg:grid-cols-2">
        <div>
          <SectionHeading title="Assumptions" />
          <ul className="space-y-1 text-[11px] leading-relaxed text-[var(--text-2)]">
            {scenario.assumptions.map((item) => (
              <li key={item} className="flex gap-2">
                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--text-3)]" />
                {item}
              </li>
            ))}
          </ul>
        </div>
        <div>
          <SectionHeading title="Limitations" />
          <ul className="space-y-1 text-[11px] leading-relaxed text-[var(--text-2)]">
            {scenario.limitations.map((item) => (
              <li key={item} className="flex gap-2">
                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                {item}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

export function ComparisonView({ comparison }: { comparison: ComparisonResponse }) {
  const objectives = Object.keys(comparison.objective_labels);
  const [primary, secondary] = objectives;
  return (
    <div className="space-y-3">
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
        <div className="rounded-lg border border-[var(--border)] p-3">
          <SectionHeading
            title="Trade-off space"
            hint={
              primary && secondary
                ? `${comparison.objective_labels[primary]} vs ${comparison.objective_labels[secondary]}`
                : "Objective comparison"
            }
          />
          <ParetoChart alternatives={comparison.alternatives} objectives={objectives} />
          <div className="mt-1 flex items-center gap-3 text-[10px] text-[var(--text-3)]">
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[var(--primary)]" /> Pareto efficient
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[var(--text-3)] opacity-60" /> Dominated
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-[var(--border)] p-3">
          <SectionHeading title="Alternatives" hint={`${comparison.alternatives.length} options scored`} />
          <div className="space-y-1.5">
            {comparison.alternatives.map((alternative) => (
              <div
                key={alternative.key}
                className="rounded-md border border-[var(--border)] px-2.5 py-2"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="truncate text-[11.5px] font-medium">{alternative.label}</div>
                    <div className="mt-0.5 line-clamp-2 text-[10px] text-[var(--text-3)]">
                      {alternative.description}
                    </div>
                  </div>
                  <Badge tone={alternative.is_pareto_efficient ? "green" : "neutral"}>
                    {alternative.is_pareto_efficient ? "Pareto" : "Dominated"}
                  </Badge>
                </div>
                <div className="mt-1.5 grid grid-cols-2 gap-x-3 gap-y-0.5 text-[10px] text-[var(--text-2)]">
                  {objectives.slice(0, 4).map((key) => (
                    <div key={key} className="flex justify-between gap-2">
                      <span className="truncate text-[var(--text-3)]">
                        {comparison.objective_labels[key]}
                      </span>
                      <span className="num shrink-0">{formatNumber(alternative.objectives[key], 1)}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {comparison.trade_off_summary ? (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5 text-[11.5px] leading-relaxed text-[var(--text-2)]">
          <span className="font-semibold text-[var(--text)]">Trade-off reading. </span>
          {comparison.trade_off_summary}
        </div>
      ) : null}

      <details className="rounded-lg border border-[var(--border)] px-3.5 py-2.5">
        <summary className="cursor-pointer text-[11px] font-medium text-[var(--text-2)]">
          Full objective table and uncertainty
        </summary>
        <div className="mt-2 overflow-x-auto">
          <table className="table-base">
            <thead>
              <tr>
                <th>Alternative</th>
                {objectives.map((key) => (
                  <th key={key} className="text-right">
                    {comparison.objective_labels[key]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {comparison.alternatives.map((alternative) => (
                <tr key={alternative.key}>
                  <td className="whitespace-nowrap text-[11.5px]">
                    {alternative.label}
                    {alternative.is_pareto_efficient ? (
                      <span className="ml-1.5 text-[9px] font-semibold uppercase tracking-wide text-[var(--positive)]">
                        pareto
                      </span>
                    ) : null}
                  </td>
                  {objectives.map((key) => {
                    const band = alternative.uncertainty[key];
                    return (
                      <td key={key} className="num text-right text-[10.5px]">
                        {formatNumber(alternative.objectives[key], 2)}
                        {band ? (
                          <span className="block text-[9px] text-[var(--text-3)]">
                            {formatNumber(band.p05, 1)} – {formatNumber(band.p95, 1)}
                          </span>
                        ) : null}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-[10px] leading-relaxed text-[var(--text-3)]">
          {comparison.assumptions.join(" ")}
        </p>
      </details>
    </div>
  );
}

export function AlternativeCaveats({ alternative }: { alternative: AlternativeResult }) {
  return (
    <ul className="space-y-1 text-[10.5px] leading-relaxed text-[var(--text-3)]">
      {alternative.caveats.map((caveat) => (
        <li key={caveat} className="flex gap-1.5">
          <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
          {caveat}
        </li>
      ))}
    </ul>
  );
}

export function ScenarioMeta({ scenario }: { scenario: ScenarioResponse }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      <Badge tone="neutral">{titleCase(String(scenario.scenario))}</Badge>
      <Badge tone="neutral">{scenario.indicators.length} indicators</Badge>
      <Badge tone="amber">Demo estimates</Badge>
    </div>
  );
}
