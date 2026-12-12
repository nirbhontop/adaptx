import { useEffect, useMemo, useState } from "react";
import { Icon } from "./Icons";
import { IndicatorGrid, ComparisonView } from "./scenario";
import {
  Badge,
  Button,
  EmptyState,
  InfoNote,
  SectionHeading,
} from "./ui";
import { api } from "../lib/api";
import {
  formatDate,
  formatDateTime,
  formatNumber,
} from "../lib/format";
import type {
  AnalysisAlternativesResponse,
  AnalysisOut,
  ClimatePreset,
  ComparisonResponse,
  CounterfactualResponse,
  ScenarioHistoryItem,
  ScenarioResponse,
} from "../lib/types";

function toNumber(value: string, fallback: number): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function inputSummary(inputs: Record<string, unknown>) {
  const rows: { label: string; value: string }[] = [];
  if (typeof inputs.area_ha === "number") {
    rows.push({ label: "Area", value: `${formatNumber(inputs.area_ha)} ha` });
  }
  if (typeof inputs.years === "number") {
    rows.push({ label: "Horizon", value: `${inputs.years} yr` });
  }
  if (typeof inputs.iterations === "number") {
    rows.push({ label: "Draws", value: formatNumber(inputs.iterations) });
  }
  if (typeof inputs.seed === "number") {
    rows.push({ label: "Seed", value: String(inputs.seed) });
  }
  if (typeof inputs.uncertainty_mode === "string") {
    rows.push({ label: "Dependence", value: inputs.uncertainty_mode });
  }
  if (typeof inputs.rainfall_factor === "number") {
    rows.push({ label: "Rainfall factor", value: inputs.rainfall_factor.toFixed(2) });
  }
  return rows;
}

export function ScenarioWorkbench({
  analysis,
  alternatives,
  scenarios,
  comparisons,
  onChanged,
}: {
  analysis: AnalysisOut;
  alternatives: AnalysisAlternativesResponse;
  scenarios: ScenarioHistoryItem[];
  comparisons: ComparisonResponse[];
  onChanged: () => void;
}) {
  const optionKeys = useMemo(
    () => alternatives.alternatives.map((option) => option.key),
    [alternatives],
  );

  const [alternative, setAlternative] = useState(optionKeys[0] ?? "");
  const [areaHa, setAreaHa] = useState("800");
  const [years, setYears] = useState(String(Math.min(100, analysis.time_horizon_years || 20)));
  const [iterations, setIterations] = useState("600");
  const [seed, setSeed] = useState("42");
  const [rainfall, setRainfall] = useState("1.0");
  const [uncertaintyMode, setUncertaintyMode] = useState<"correlated" | "independent">(
    "correlated",
  );

  const [simulating, setSimulating] = useState(false);
  const [simError, setSimError] = useState<string | null>(null);
  const [result, setResult] = useState<ScenarioResponse | null>(null);
  const [selectedHistory, setSelectedHistory] = useState<ScenarioHistoryItem | null>(null);

  const [compareKeys, setCompareKeys] = useState<string[]>(optionKeys);
  const [compareIterations, setCompareIterations] = useState("300");
  const [compareSeed, setCompareSeed] = useState("42");
  const [comparing, setComparing] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [comparison, setComparison] = useState<ComparisonResponse | null>(
    comparisons[0] ?? null,
  );

  const [climatePreset, setClimatePreset] = useState<ClimatePreset>("wet_extreme");
  const [counterfactual, setCounterfactual] = useState<CounterfactualResponse | null>(null);
  const [counterfactualBusy, setCounterfactualBusy] = useState(false);
  const [counterfactualError, setCounterfactualError] = useState<string | null>(null);

  useEffect(() => {
    setAlternative(optionKeys[0] ?? "");
    setCompareKeys(optionKeys);
    setResult(null);
    setSelectedHistory(null);
    setComparison(comparisons[0] ?? null);
    setCounterfactual(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [analysis.id]);

  async function simulate() {
    setSimulating(true);
    setSimError(null);
    setSelectedHistory(null);
    try {
      const response = await api.simulate(analysis.id, {
        alternative,
        area_ha: Math.min(1_000_000, Math.max(1, toNumber(areaHa, 800))),
        years: Math.min(100, Math.max(1, Math.round(toNumber(years, 20)))),
        iterations: Math.min(20000, Math.max(200, Math.round(toNumber(iterations, 600)))),
        seed: Math.max(0, Math.round(toNumber(seed, 42))),
        rainfall_factor: Math.min(1.5, Math.max(0.5, toNumber(rainfall, 1))),
        parameter_overrides: {},
        uncertainty_mode: uncertaintyMode,
      });
      setResult(response);
      onChanged();
    } catch (cause) {
      setSimError(cause instanceof Error ? cause.message : "The scenario could not be simulated.");
    } finally {
      setSimulating(false);
    }
  }

  async function compare() {
    if (compareKeys.length < 2) return;
    setComparing(true);
    setCompareError(null);
    try {
      const response = await api.compare(analysis.id, {
        analysis_id: analysis.id,
        alternatives: compareKeys,
        area_ha: Math.min(1_000_000, Math.max(1, toNumber(areaHa, 800))),
        years: Math.min(100, Math.max(1, Math.round(toNumber(years, 20)))),
        iterations: Math.min(
          5000,
          Math.max(100, Math.round(toNumber(compareIterations, 300))),
        ),
        seed: Math.max(0, Math.round(toNumber(compareSeed, 42))),
        uncertainty_mode: uncertaintyMode,
      });
      setComparison(response);
      onChanged();
    } catch (cause) {
      setCompareError(
        cause instanceof Error ? cause.message : "The comparison could not be completed.",
      );
    } finally {
      setComparing(false);
    }
  }

  async function runCounterfactual() {
    setCounterfactualBusy(true);
    setCounterfactualError(null);
    try {
      const response = await api.counterfactual(analysis.id, {
        analysis_id: analysis.id,
        intervention: alternative || null,
        alternatives: compareKeys.filter((key) => key !== alternative).slice(0, 5),
        climate_preset: climatePreset,
        area_ha: Math.min(1_000_000, Math.max(1, toNumber(areaHa, 800))),
        years: Math.min(100, Math.max(1, Math.round(toNumber(years, 20)))),
        iterations: Math.min(
          5000,
          Math.max(100, Math.round(toNumber(compareIterations, 300))),
        ),
        seed: Math.max(0, Math.round(toNumber(compareSeed, 42))),
        uncertainty_mode: uncertaintyMode,
      });
      setCounterfactual(response);
      onChanged();
    } catch (cause) {
      setCounterfactualError(
        cause instanceof Error ? cause.message : "The counterfactual frame could not be run.",
      );
    } finally {
      setCounterfactualBusy(false);
    }
  }

  const activeHistory = selectedHistory;
  const activeAlternative = alternatives.alternatives.find((option) => option.key === alternative);

  return (
    <div className="space-y-4">
      <section className="panel">
        <SectionHeading
          title="Run a scenario"
          hint={`${alternatives.category_label} family · seeded Monte Carlo over demo parameter ranges`}
          action={<Badge tone="amber">Demo estimates</Badge>}
        />

        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-6">
          <div className="sm:col-span-2">
            <label className="field-label" htmlFor="scenario-alternative">
              Design alternative
            </label>
            <select
              id="scenario-alternative"
              className="select"
              value={alternative}
              onChange={(event) => setAlternative(event.target.value)}
            >
              {alternatives.alternatives.map((option) => (
                <option key={option.key} value={option.key}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="field-label" htmlFor="scenario-area">
              Area (ha)
            </label>
            <input
              id="scenario-area"
              className="input"
              type="number"
              min={1}
              value={areaHa}
              onChange={(event) => setAreaHa(event.target.value)}
            />
          </div>
          <div>
            <label className="field-label" htmlFor="scenario-years">
              Horizon (yr)
            </label>
            <input
              id="scenario-years"
              className="input"
              type="number"
              min={1}
              max={100}
              value={years}
              onChange={(event) => setYears(event.target.value)}
            />
          </div>
          <div>
            <label className="field-label" htmlFor="scenario-iterations">
              Draws
            </label>
            <input
              id="scenario-iterations"
              className="input"
              type="number"
              min={200}
              max={20000}
              step={100}
              value={iterations}
              onChange={(event) => setIterations(event.target.value)}
            />
          </div>
          <div>
            <label className="field-label" htmlFor="scenario-rainfall">
              Rainfall factor
            </label>
            <input
              id="scenario-rainfall"
              className="input"
              type="number"
              min={0.5}
              max={1.5}
              step={0.05}
              value={rainfall}
              onChange={(event) => setRainfall(event.target.value)}
            />
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-3">
          <div className="w-28">
            <label className="field-label" htmlFor="scenario-seed">
              Seed
            </label>
            <input
              id="scenario-seed"
              className="input"
              type="number"
              min={0}
              value={seed}
              onChange={(event) => setSeed(event.target.value)}
            />
          </div>
          <div className="w-44">
            <label className="field-label" htmlFor="scenario-dependence">
              Input dependence
            </label>
            <select
              id="scenario-dependence"
              className="select"
              value={uncertaintyMode}
              onChange={(event) =>
                setUncertaintyMode(event.target.value as "correlated" | "independent")
              }
            >
              <option value="correlated">Correlated (copula)</option>
              <option value="independent">Independent draws</option>
            </select>
          </div>
          <Button
            variant="primary"
            className="mt-5"
            onClick={simulate}
            loading={simulating}
            icon={<Icon name="flask" />}
            disabled={!alternative}
          >
            {simulating ? "Running draws" : "Simulate scenario"}
          </Button>
          <span className="mt-5 text-[10.5px] text-[var(--text-3)]">
            Same seed and inputs reproduce the same output.
          </span>
        </div>

        {simError ? (
          <p className="mt-3 rounded-md border border-[color-mix(in_srgb,var(--danger)_30%,transparent)] bg-[var(--danger-soft)] px-3 py-2 text-[11.5px] text-[var(--danger)]">
            {simError}
          </p>
        ) : null}

        {activeAlternative ? (
          <p className="mt-3 border-t border-[var(--border)] pt-2.5 text-[10.5px] leading-relaxed text-[var(--text-3)]">
            <span className="font-medium text-[var(--text-2)]">{activeAlternative.label}:</span>{" "}
            {activeAlternative.description}
          </p>
        ) : null}
      </section>

      {result ? (
        <section className="panel">
          <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
            <SectionHeading
              title={`Result · ${result.scenario_label}`}
              hint={`Simulated ${formatDateTime(result.created_at)} · ${formatNumber(
                Number(result.provenance.iterations ?? 0),
              )} draws · seed ${String(result.provenance.seed ?? "—")} · ${
                result.uncertainty_mode === "correlated" ? "correlated" : "independent"
              } inputs`}
            />
            <Button size="sm" variant="ghost" onClick={() => setResult(null)}>
              Clear result
            </Button>
          </div>

          <div className="space-y-4">
            <IndicatorGrid indicators={result.indicators} />

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-lg border border-[var(--border)] p-3.5">
                <SectionHeading title="Sensitivity" hint="Spearman rank correlation on the composite" />
                <div className="space-y-2">
                  {result.sensitivity.map((item) => (
                    <div key={item.parameter} className="flex items-center gap-2">
                      <span className="min-w-0 flex-1 truncate text-[11px] text-[var(--text-2)]">
                        {item.label}
                      </span>
                      <div className="h-2 w-32 overflow-hidden rounded-full bg-[var(--surface-3)]">
                        <div
                          className="h-full rounded-full"
                          style={{
                            width: `${Math.min(100, Math.abs(item.rank_correlation) * 100)}%`,
                            background:
                              item.rank_correlation >= 0 ? "var(--primary)" : "var(--warning)",
                          }}
                        />
                      </div>
                      <span className="num w-10 text-right text-[10px] text-[var(--text-3)]">
                        {item.rank_correlation.toFixed(2)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-lg border border-[var(--border)] p-3.5">
                <SectionHeading title="Sampled parameters" hint="Triangular input ranges and realised draws" />
                <div className="overflow-x-auto">
                  <table className="table-base">
                    <thead>
                      <tr>
                        <th>Parameter</th>
                        <th className="text-right">Range</th>
                        <th className="text-right">Median</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.parameter_summary.map((item) => (
                        <tr key={item.parameter}>
                          <td className="text-[11px]">{item.label}</td>
                          <td className="num text-right text-[10.5px] text-[var(--text-2)]">
                            {formatNumber(item.range[0], 2)} – {formatNumber(item.range[1], 2)}
                          </td>
                          <td className="num text-right text-[10.5px]">
                            {formatNumber(item.sample_median, 3)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>

            {result.correlations.length ? (
              <div className="rounded-lg border border-[var(--border)] p-3.5">
                <SectionHeading
                  title="Input dependence"
                  hint="Target assumption vs realised Spearman correlation in the seeded draws"
                  action={
                    <Badge tone={result.uncertainty_mode === "correlated" ? "green" : "neutral"}>
                      {result.uncertainty_mode === "correlated" ? "Copula" : "Independent"}
                    </Badge>
                  }
                />
                <div className="overflow-x-auto">
                  <table className="table-base">
                    <thead>
                      <tr>
                        <th>Parameter pair</th>
                        <th className="text-right">Target</th>
                        <th className="text-right">Realised</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.correlations.map((pair) => (
                        <tr key={`${pair.parameter_a}-${pair.parameter_b}`}>
                          <td className="text-[10.5px] leading-snug text-[var(--text-2)]">
                            {pair.label_a} ↔ {pair.label_b}
                          </td>
                          <td className="num text-right text-[10.5px] text-[var(--text-3)]">
                            {pair.target_rho.toFixed(2)}
                          </td>
                          <td className="num text-right text-[10.5px]">
                            {pair.realized_rho.toFixed(2)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="mt-2 text-[10px] leading-relaxed text-[var(--text-3)]">
                  Dependence assumptions are demo elicitations, not fitted local correlations.
                </p>
              </div>
            ) : null}

            <div className="grid gap-4 lg:grid-cols-2">
              <div>
                <SectionHeading title="Assumptions" />
                <ul className="space-y-1.5 text-[11px] leading-relaxed text-[var(--text-2)]">
                  {result.assumptions.map((item) => (
                    <li key={item} className="flex gap-2">
                      <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--text-3)]" />
                      {item}
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <SectionHeading title="Limitations" />
                <ul className="space-y-1.5 text-[11px] leading-relaxed text-[var(--text-2)]">
                  {result.limitations.map((item) => (
                    <li key={item} className="flex gap-2">
                      <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                      {item}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>
      ) : null}

      {activeHistory ? (
        <section className="panel">
          <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
            <SectionHeading
              title={`Saved run · ${activeHistory.scenario_label}`}
              hint={`${formatDateTime(activeHistory.created_at)} · stored indicators only`}
              action={<Badge tone="neutral">History</Badge>}
            />
            <Button size="sm" variant="ghost" onClick={() => setSelectedHistory(null)}>
              Close
            </Button>
          </div>
          {activeHistory.indicators.length ? (
            <IndicatorGrid indicators={activeHistory.indicators} />
          ) : (
            <p className="text-xs text-[var(--text-3)]">
              This stored run contains no indicator records.
            </p>
          )}
          <div className="mt-3 grid gap-3 border-t border-[var(--border)] pt-3 sm:grid-cols-2">
            <div className="flex flex-wrap gap-x-5 gap-y-1">
              {inputSummary(activeHistory.inputs).map((row) => (
                <div key={row.label} className="text-[10.5px] text-[var(--text-3)]">
                  {row.label}: <span className="num text-[var(--text-2)]">{row.value}</span>
                </div>
              ))}
            </div>
            <div className="text-[10.5px] leading-relaxed text-[var(--text-3)]">
              {activeHistory.assumptions[0] ??
                "Stored scenario history keeps indicator results and assumptions."}
            </div>
          </div>
        </section>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.55fr)]">
        <section className="panel">
          <SectionHeading
            title="Scenario history"
            hint={`${scenarios.length} saved run${scenarios.length === 1 ? "" : "s"} for this assessment`}
          />
          {scenarios.length ? (
            <div className="space-y-1">
              {scenarios.slice(0, 10).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setSelectedHistory(item);
                    setResult(null);
                  }}
                  className={`block w-full rounded-md border px-2.5 py-2 text-left transition ${
                    selectedHistory?.id === item.id
                      ? "border-[var(--primary-border)] bg-[var(--primary-soft)]"
                      : "border-transparent hover:border-[var(--border)] hover:bg-[var(--surface-2)]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-[11.5px] font-medium">
                      {item.scenario_label}
                    </span>
                    <span className="num shrink-0 text-[10px] text-[var(--text-3)]">
                      {typeof item.inputs.iterations === "number"
                        ? `${formatNumber(item.inputs.iterations)} draws`
                        : ""}
                    </span>
                  </div>
                  <div className="mt-0.5 flex items-center justify-between gap-2 text-[10px] text-[var(--text-3)]">
                    <span className="truncate">{item.name}</span>
                    <span className="shrink-0">{formatDate(item.created_at)}</span>
                  </div>
                </button>
              ))}
            </div>
          ) : (
            <EmptyState
              icon="flask"
              title="No scenarios yet"
              description="Run a scenario to store indicator distributions for this assessment."
            />
          )}
        </section>

        <section className="panel">
          <SectionHeading
            title="Compare design alternatives"
            hint="Score 2–8 alternatives and identify the Pareto-efficient set"
            action={<Badge tone="amber">Demo estimates</Badge>}
          />

          <div className="grid gap-1.5 sm:grid-cols-2">
            {alternatives.alternatives.map((option) => {
              const checked = compareKeys.includes(option.key);
              return (
                <label
                  key={option.key}
                  className={`flex cursor-pointer items-start gap-2 rounded-md border px-2.5 py-2 text-[11px] transition ${
                    checked
                      ? "border-[var(--primary-border)] bg-[var(--primary-soft)]"
                      : "border-[var(--border)] hover:bg-[var(--surface-2)]"
                  }`}
                >
                  <input
                    type="checkbox"
                    className="mt-0.5 h-3.5 w-3.5 accent-[var(--primary)]"
                    checked={checked}
                    onChange={(event) =>
                      setCompareKeys((current) =>
                        event.target.checked
                          ? [...current, option.key]
                          : current.filter((key) => key !== option.key),
                      )
                    }
                  />
                  <span className="min-w-0">
                    <span className="block font-medium text-[var(--text)]">{option.label}</span>
                    <span className="mt-0.5 line-clamp-2 block text-[10px] leading-snug text-[var(--text-3)]">
                      {option.description}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>

          <div className="mt-3 flex flex-wrap items-end gap-3">
            <div className="w-24">
              <label className="field-label" htmlFor="compare-iterations">
                Draws
              </label>
              <input
                id="compare-iterations"
                className="input"
                type="number"
                min={100}
                max={5000}
                step={100}
                value={compareIterations}
                onChange={(event) => setCompareIterations(event.target.value)}
              />
            </div>
            <div className="w-24">
              <label className="field-label" htmlFor="compare-seed">
                Seed
              </label>
              <input
                id="compare-seed"
                className="input"
                type="number"
                min={0}
                value={compareSeed}
                onChange={(event) => setCompareSeed(event.target.value)}
              />
            </div>
            <Button
              variant="primary"
              onClick={compare}
              loading={comparing}
              disabled={compareKeys.length < 2}
              icon={<Icon name="layers" />}
            >
              {comparing ? "Comparing" : `Compare ${compareKeys.length}`}
            </Button>
            {compareKeys.length < 2 ? (
              <span className="text-[10.5px] text-[var(--text-3)]">
                Select at least two alternatives.
              </span>
            ) : null}
          </div>

          {compareError ? (
            <p className="mt-3 rounded-md border border-[color-mix(in_srgb,var(--danger)_30%,transparent)] bg-[var(--danger-soft)] px-3 py-2 text-[11.5px] text-[var(--danger)]">
              {compareError}
            </p>
          ) : null}

          {comparison ? (
            <div className="mt-4 border-t border-[var(--border)] pt-3">
              <ComparisonView comparison={comparison} />
            </div>
          ) : (
            <p className="mt-3 text-[10.5px] leading-relaxed text-[var(--text-3)]">
              No comparison has been run for this assessment yet.
            </p>
          )}

          {comparisons.length > 1 ? (
            <details className="mt-3 border-t border-[var(--border)] pt-2">
              <summary className="cursor-pointer text-[11px] font-medium text-[var(--text-2)]">
                Earlier comparisons ({comparisons.length - 1})
              </summary>
              <div className="mt-2 space-y-1">
                {comparisons.map((item) => (
                  <button
                    key={item.id ?? item.created_at ?? "comparison"}
                    type="button"
                    onClick={() => setComparison(item)}
                    className={`flex w-full items-center justify-between gap-2 rounded px-2 py-1.5 text-left text-[10.5px] ${
                      comparison?.id === item.id
                        ? "bg-[var(--primary-soft)] text-[var(--primary)]"
                        : "text-[var(--text-2)] hover:bg-[var(--surface-2)]"
                    }`}
                  >
                    <span className="truncate">
                      {item.alternatives.length} alternatives · Pareto:{" "}
                      {item.pareto_keys.join(", ") || "—"}
                    </span>
                    <span className="shrink-0 text-[var(--text-3)]">
                      {formatDate(item.created_at)}
                    </span>
                  </button>
                ))}
              </div>
            </details>
          ) : null}
        </section>
      </div>

      <section className="panel">
        <SectionHeading
          title="Counterfactual frame"
          hint="No intervention vs proposed design vs alternatives, under current or extreme climate"
          action={<Badge tone="amber">Demo stress frame</Badge>}
        />
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-48">
            <label className="field-label" htmlFor="counterfactual-climate">
              Climate frame
            </label>
            <select
              id="counterfactual-climate"
              className="select"
              value={climatePreset}
              onChange={(event) => setClimatePreset(event.target.value as ClimatePreset)}
            >
              <option value="current">Current climate</option>
              <option value="wet_extreme">Wet extreme</option>
              <option value="dry_extreme">Dry extreme</option>
            </select>
          </div>
          <div className="min-w-[180px] flex-1">
            <p className="pb-2 text-[10.5px] leading-relaxed text-[var(--text-3)]">
              Proposed design:{" "}
              <span className="font-medium text-[var(--text-2)]">
                {alternatives.alternatives.find((option) => option.key === alternative)?.label ??
                  "select a design"}
              </span>
              . Alternatives come from the comparison selection ({compareKeys.length} selected).
            </p>
          </div>
          <Button
            variant="primary"
            onClick={runCounterfactual}
            loading={counterfactualBusy}
            icon={<Icon name="layers" />}
            disabled={!alternative}
          >
            {counterfactualBusy ? "Evaluating frames" : "Run counterfactual"}
          </Button>
        </div>

        {counterfactualError ? (
          <p className="mt-3 rounded-md border border-[color-mix(in_srgb,var(--danger)_30%,transparent)] bg-[var(--danger-soft)] px-3 py-2 text-[11.5px] text-[var(--danger)]">
            {counterfactualError}
          </p>
        ) : null}

        {counterfactual ? (
          <div className="mt-4 border-t border-[var(--border)] pt-3">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <p className="text-[11px] text-[var(--text-2)]">
                {counterfactual.climate_label} · rainfall factor{" "}
                <span className="num">{counterfactual.rainfall_factor.toFixed(2)}</span> ·{" "}
                {counterfactual.rows.length} frames
              </p>
              <Button size="sm" variant="ghost" onClick={() => setCounterfactual(null)}>
                Clear
              </Button>
            </div>
            <div className="overflow-x-auto">
              <table className="table-base">
                <thead>
                  <tr>
                    <th className="min-w-[220px]">Frame</th>
                    {Object.entries(counterfactual.objective_labels)
                      .slice(0, 5)
                      .map(([key, label]) => (
                        <th key={key} className="text-right">
                          {label}
                        </th>
                      ))}
                  </tr>
                </thead>
                <tbody>
                  {counterfactual.rows.map((row) => (
                    <tr key={row.key}>
                      <td>
                        <span className="flex items-center gap-1.5">
                          <Badge
                            tone={
                              row.kind === "baseline"
                                ? "amber"
                                : row.kind === "proposed"
                                  ? "green"
                                  : "neutral"
                            }
                          >
                            {row.kind}
                          </Badge>
                          <span className="text-[10.5px] leading-snug text-[var(--text-2)]">
                            {row.label}
                          </span>
                        </span>
                      </td>
                      {Object.keys(counterfactual.objective_labels)
                        .slice(0, 5)
                        .map((key) => (
                          <td key={key} className="num text-right text-[10.5px]">
                            {typeof row.values[key] === "number"
                              ? row.values[key].toFixed(2)
                              : "—"}
                          </td>
                        ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-[10px] leading-relaxed text-[var(--text-3)]">
              {counterfactual.baseline_note}
            </p>
          </div>
        ) : (
          <p className="mt-3 text-[10.5px] leading-relaxed text-[var(--text-3)]">
            Run the frame to place the current-climate baseline, proposed design, selected
            alternatives and their climate-stressed variants side by side. Baseline offsets are
            demo screening values, not downscaled climate projections.
          </p>
        )}
      </section>

      <InfoNote tone="neutral">
        Scenario outputs use triangular demo ranges and deterministic formulas. Indicators show the
        intervention minus baseline median with p05–p95 uncertainty. They are stress-test signals,
        not forecasts; replace demo ranges with local measurements before investment decisions.
      </InfoNote>
    </div>
  );
}
