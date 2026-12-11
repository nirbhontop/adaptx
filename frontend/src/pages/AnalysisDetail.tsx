import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../lib/api";
import {
  classificationTone,
  formatDate,
  signed,
  titleCase,
} from "../lib/format";
import type {
  AlternativeSummary,
  AnalysisOut,
  ComparisonResponse,
  PathwayOut,
  ScenarioResponse,
  SimulationOptions,
} from "../lib/types";
import { ClassificationBadge, InferredBadge, Tag } from "../components/Badges";
import { EmptyState, ErrorBanner, Loading, Panel } from "../components/Panels";

type Tab = "pathways" | "scenario" | "comparison" | "assumptions";

const FACTOR_LABELS: Record<string, string> = {
  evidence_quality: "Evidence quality",
  relationship_confidence: "Relationship confidence",
  mechanistic_plausibility: "Mechanistic plausibility",
  spatial_compatibility: "Spatial compatibility",
  temporal_compatibility: "Temporal compatibility",
  contradiction_adjustment: "Contradiction adjustment",
  unsupported_edge_penalty: "Unsupported-edge penalty",
};

export default function AnalysisDetail() {
  const { id = "" } = useParams();
  const [analysis, setAnalysis] = useState<AnalysisOut | null>(null);
  const [pathways, setPathways] = useState<PathwayOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("pathways");
  const [running, setRunning] = useState(false);

  useEffect(() => {
    Promise.all([api.analysis(id), api.pathways(id)])
      .then(([analysisResponse, pathwayResponse]) => {
        setAnalysis(analysisResponse);
        setPathways(pathwayResponse);
      })
      .catch((err: Error) => setError(err.message));
  }, [id]);

  async function handleRun() {
    setRunning(true);
    setError(null);
    try {
      await api.runAnalysis(id);
      const [analysisResponse, pathwayResponse] = await Promise.all([
        api.analysis(id),
        api.pathways(id),
      ]);
      setAnalysis(analysisResponse);
      setPathways(pathwayResponse);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setRunning(false);
    }
  }

  if (error && !analysis) return <ErrorBanner message={error} />;
  if (!analysis) return <Loading label="Loading analysis" />;

  const counts = (() => {
    const supported = pathways.filter((item) =>
      ["directly_supported", "indirectly_supported", "partially_supported"].includes(
        item.classification
      )
    ).length;
    const verification = pathways.filter(
      (item) => item.classification === "hypothesis_requiring_verification"
    ).length;
    const contradicted = pathways.filter(
      (item) => item.classification === "contradicted_by_evidence"
    ).length;
    return { supported, verification, contradicted };
  })();

  const tabs: { key: Tab; label: string; count?: number }[] = [
    { key: "pathways", label: "Pathways", count: pathways.length },
    { key: "scenario", label: "Scenario lab" },
    { key: "comparison", label: "Alternatives" },
    { key: "assumptions", label: "Assumptions & sources" },
  ];

  return (
    <div>
      <div className="mb-5 animate-rise">
        <Link to="/analyses" className="text-[11px] text-slate-500 hover:text-slate-300">
          ← All analyses
        </Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Tag tone="moss">{titleCase(analysis.intervention_type)}</Tag>
              <Tag>{analysis.location}</Tag>
              <Tag tone={analysis.status === "analyzed" ? "blue" : "amber"}>{analysis.status}</Tag>
              <span className="font-mono text-[10px] text-slate-600">
                {analysis.time_horizon_years}-year horizon · {analysis.extraction_mode}
              </span>
            </div>
            <h1 className="mt-2 max-w-4xl font-display text-2xl leading-snug text-slate-100 lg:text-3xl">
              {analysis.title}
            </h1>
            <p className="mt-2 max-w-4xl text-xs leading-relaxed text-slate-400">{analysis.summary}</p>
          </div>
          <button type="button" className="btn-ember" onClick={handleRun} disabled={running}>
            {running ? "Scanning graph…" : "Re-run discovery"}
          </button>
        </div>
      </div>

      <ErrorBanner message={error} />

      <div className="mb-5 grid gap-3 sm:grid-cols-4">
        <Metric label="Candidate pathways" value={pathways.length} />
        <Metric label="Supported or partial" value={counts.supported} tone="text-signal-green" />
        <Metric label="Requiring verification" value={counts.verification} tone="text-signal-violet" />
        <Metric label="Contradicted" value={counts.contradicted} tone="text-signal-red" />
      </div>

      <div className="mb-4 flex gap-1 overflow-x-auto border-b border-ink-700/60">
        {tabs.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key)}
            className={`whitespace-nowrap border-b-2 px-4 py-2.5 text-xs transition ${
              tab === item.key
                ? "border-moss-500 text-moss-400"
                : "border-transparent text-slate-500 hover:text-slate-300"
            }`}
          >
            {item.label}
            {item.count !== undefined ? (
              <span className="ml-1.5 font-mono text-[10px] text-slate-600">{item.count}</span>
            ) : null}
          </button>
        ))}
      </div>

      {tab === "pathways" && <PathwayList pathways={pathways} onReviewed={(updated) => setPathways((items) => items.map((item) => (item.id === updated.id ? updated : item)))} />}
      {tab === "scenario" && <ScenarioLab analysis={analysis} />}
      {tab === "comparison" && <ComparisonLab analysis={analysis} />}
      {tab === "assumptions" && <Assumptions analysis={analysis} />}
    </div>
  );
}

function Metric({ label, value, tone = "text-slate-100" }: { label: string; value: number; tone?: string }) {
  return (
    <div className="panel-flat px-4 py-3">
      <div className="eyebrow">{label}</div>
      <div className={`mt-1 font-display text-2xl ${tone}`}>{value}</div>
    </div>
  );
}

function PathwayList({
  pathways,
  onReviewed,
}: {
  pathways: PathwayOut[];
  onReviewed: (pathway: PathwayOut) => void;
}) {
  const [filter, setFilter] = useState("all");
  const filtered = pathways.filter((pathway) =>
    filter === "all" ? true : pathway.classification === filter
  );

  if (pathways.length === 0) {
    return (
      <Panel>
        <EmptyState
          title="No candidate pathways"
          detail="Run discovery to scan the graph for bounded adverse pathways. Absence of a pathway is not evidence of safety."
        />
      </Panel>
    );
  }

  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-1.5">
        {[
          ["all", "All"],
          ["indirectly_supported", "Indirect"],
          ["partially_supported", "Partial"],
          ["hypothesis_requiring_verification", "Needs verification"],
          ["contradicted_by_evidence", "Contradicted"],
          ["insufficient_evidence", "Insufficient"],
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setFilter(key)}
            className={`rounded-full border px-3 py-1 text-[10px] transition ${
              filter === key
                ? "border-moss-500/60 bg-moss-600/15 text-moss-400"
                : "border-ink-600 text-slate-500 hover:text-slate-300"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="space-y-3">
        {filtered.map((pathway) => (
          <PathwayCard key={pathway.id} pathway={pathway} onReviewed={onReviewed} />
        ))}
      </div>
    </div>
  );
}

function PathwayCard({
  pathway,
  onReviewed,
}: {
  pathway: PathwayOut;
  onReviewed: (pathway: PathwayOut) => void;
}) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState(pathway.reviewer_note);
  const [saving, setSaving] = useState(false);
  const [reviewError, setReviewError] = useState<string | null>(null);

  async function review(status: string) {
    setSaving(true);
    setReviewError(null);
    try {
      const updated = await api.reviewPathway(pathway.id, {
        review_status: status,
        reviewer_note: note,
      });
      onReviewed(updated);
    } catch (err) {
      setReviewError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  const nodes = pathway.node_sequence as { id: string; label: string; node_type: string; is_adverse?: boolean }[];
  const explanation = pathway.explanation as {
    classification_reason?: string;
    next_checks?: string[];
    hard_constraints?: string[];
    unsupported_edge_count?: number;
    contradiction_count?: number;
  };

  return (
    <article id={`pathway-${pathway.id}`} className="panel overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 py-4">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <ClassificationBadge value={pathway.classification} />
            <span className="font-mono text-[10px] text-slate-600">
              {pathway.hops} hop{pathway.hops === 1 ? "" : "s"} · {pathway.review_status}
            </span>
            {(explanation.unsupported_edge_count ?? 0) > 0 ? (
              <Tag tone="violet">{explanation.unsupported_edge_count} unsupported</Tag>
            ) : null}
            {(explanation.contradiction_count ?? 0) > 0 ? (
              <Tag tone="red">{explanation.contradiction_count} contradiction</Tag>
            ) : null}
          </div>
          <h3 className="mt-2 text-sm leading-relaxed text-slate-200">{pathway.name}</h3>
        </div>
        <div className="flex items-center gap-4">
          <div className="text-right">
            <div className="font-mono text-xl text-slate-100">{pathway.score.toFixed(1)}</div>
            <div className="font-mono text-[8px] uppercase tracking-wider text-slate-600">index</div>
          </div>
          <button type="button" className="btn-ghost !px-3 !py-1.5 text-[11px]" onClick={() => setOpen((value) => !value)}>
            {open ? "Collapse" : "Inspect"}
          </button>
        </div>
      </div>

      <div className="border-t border-ink-800/70 px-5 py-3">
        <div className="flex flex-wrap items-center gap-y-2">
          {nodes.map((node, index) => (
            <div key={`${node.id}-${index}`} className="flex items-center">
              <span
                className={`rounded-md border px-2 py-1 text-[10px] ${
                  node.is_adverse
                    ? "border-signal-red/40 bg-signal-red/10 text-signal-red"
                    : node.node_type === "intervention"
                      ? "border-moss-600/40 bg-moss-600/10 text-moss-400"
                      : "border-ink-600 bg-ink-850 text-slate-300"
                }`}
                title={node.node_type}
              >
                {node.label}
              </span>
              {index < nodes.length - 1 ? <span className="px-1.5 text-slate-600">→</span> : null}
            </div>
          ))}
        </div>
      </div>

      {open && (
        <div className="border-t border-ink-800 bg-ink-950/40 px-5 py-4">
          <p className="mb-4 max-w-3xl text-xs leading-relaxed text-slate-400">
            {explanation.classification_reason}
          </p>

          <div className="grid gap-5 lg:grid-cols-2">
            <div>
              <div className="eyebrow mb-2">Score decomposition</div>
              <div className="space-y-1.5">
                {Object.entries(FACTOR_LABELS).map(([key, label]) => {
                  const value = pathway.factor_scores[key] ?? 0;
                  return (
                    <div key={key} className="flex items-center gap-2">
                      <span className="w-40 shrink-0 text-[10px] text-slate-500">{label}</span>
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-ink-800">
                        <div
                          className={`h-full rounded-full ${
                            key === "contradiction_adjustment" || key === "unsupported_edge_penalty"
                              ? "bg-signal-amber/70"
                              : "bg-moss-500/70"
                          }`}
                          style={{ width: `${Math.min(100, value * 100)}%` }}
                        />
                      </div>
                      <span className="w-9 text-right font-mono text-[10px] text-slate-500">
                        {value.toFixed(2)}
                      </span>
                    </div>
                  );
                })}
              </div>
              <p className="mt-2 text-[10px] leading-relaxed text-slate-600">
                Composite index = product of factors × 100. A ranking aid, never a probability.
              </p>
            </div>

            <div>
              <div className="eyebrow mb-2">Edge evidence</div>
              <div className="space-y-2">
                {pathway.edges.map((edge) => (
                  <div key={edge.id} className="rounded-lg border border-ink-700/70 bg-ink-900/60 p-2.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[10px] text-slate-300">
                        {edge.source} → {edge.target}
                      </span>
                      <Tag tone="neutral">{edge.evidence_class}</Tag>
                      {edge.is_inferred ? <InferredBadge /> : null}
                      <span className="ml-auto font-mono text-[9px] text-slate-600">
                        conf {edge.confidence.toFixed(2)}
                      </span>
                    </div>
                    {edge.excerpt ? (
                      <p className="mt-1.5 text-[10px] leading-relaxed text-slate-500">“{edge.excerpt}”</p>
                    ) : null}
                    <div className="mt-1 font-mono text-[9px] text-slate-600">
                      {edge.document_title ?? "No direct citation"}
                      {edge.page_ref ? ` · ${edge.page_ref}` : ""}
                      {edge.doi ? ` · ${edge.doi}` : ""}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {pathway.counterevidence.length > 0 && (
            <div className="mt-4 rounded-lg border border-signal-red/25 bg-signal-red/5 p-3">
              <div className="eyebrow mb-1.5 text-signal-red/80">Counterevidence</div>
              {pathway.counterevidence.map((item, index) => (
                <p key={index} className="text-[10px] leading-relaxed text-slate-400">
                  {String(item.note ?? "")} {item.document_title ? `— ${String(item.document_title)}` : ""}
                </p>
              ))}
            </div>
          )}

          {explanation.hard_constraints && explanation.hard_constraints.length > 0 && (
            <div className="mt-3">
              <div className="eyebrow mb-1.5">Conditions & constraints</div>
              <div className="flex flex-wrap gap-1.5">
                {explanation.hard_constraints.map((constraint) => (
                  <Tag key={constraint} tone="amber">
                    {constraint}
                  </Tag>
                ))}
              </div>
            </div>
          )}

          {explanation.next_checks && (
            <div className="mt-3">
              <div className="eyebrow mb-1.5">Next checks</div>
              <ol className="space-y-1">
                {explanation.next_checks.map((check, index) => (
                  <li key={check} className="text-[10px] leading-relaxed text-slate-500">
                    {index + 1}. {check}
                  </li>
                ))}
              </ol>
            </div>
          )}

          <div className="mt-4 border-t border-ink-800 pt-3">
            <div className="eyebrow mb-2">Expert review</div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                value={note}
                onChange={(event) => setNote(event.target.value)}
                className="input !w-auto min-w-[240px] flex-1 !py-1.5 text-[11px]"
                placeholder="Reviewer note (required context for validation or rejection)"
              />
              {["under_review", "expert_validated", "rejected"].map((status) => (
                <button
                  key={status}
                  type="button"
                  disabled={saving}
                  className="btn-ghost !px-2.5 !py-1.5 text-[10px]"
                  onClick={() => review(status)}
                >
                  {titleCase(status)}
                </button>
              ))}
            </div>
            {reviewError ? <p className="mt-1 text-[10px] text-signal-red">{reviewError}</p> : null}
          </div>
        </div>
      )}
    </article>
  );
}

function ScenarioLab({ analysis }: { analysis: AnalysisOut }) {
  const [alternatives, setAlternatives] = useState<AlternativeSummary[]>([]);
  const [options, setOptions] = useState<SimulationOptions>({
    alternative: "native_restoration",
    rainfall_factor: 1,
    area_ha: 1000,
    years: 20,
    iterations: 1200,
    seed: 42,
    parameter_overrides: {},
  });
  const [result, setResult] = useState<ScenarioResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.alternatives().then((response) => setAlternatives(response.alternatives)).catch(() => undefined);
  }, []);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      setResult(await api.simulate(analysis.id, options));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-5 xl:grid-cols-3">
      <Panel title="Monte Carlo options" subtitle="Demo parameter ranges; not site calibration">
        <div className="space-y-3 p-4">
          <div>
            <label className="label">Alternative</label>
            <select
              value={options.alternative}
              onChange={(event) => setOptions({ ...options, alternative: event.target.value })}
              className="input"
            >
              {alternatives.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <NumberField
              label="Area (ha)"
              value={options.area_ha}
              min={1}
              onChange={(value) => setOptions({ ...options, area_ha: value })}
            />
            <NumberField
              label="Years"
              value={options.years}
              min={1}
              max={100}
              onChange={(value) => setOptions({ ...options, years: value })}
            />
            <NumberField
              label="Iterations"
              value={options.iterations}
              min={200}
              max={20000}
              step={100}
              onChange={(value) => setOptions({ ...options, iterations: value })}
            />
            <NumberField
              label="Seed"
              value={options.seed}
              min={0}
              onChange={(value) => setOptions({ ...options, seed: value })}
            />
          </div>
          <div>
            <label className="label">Rainfall factor: {options.rainfall_factor.toFixed(2)}</label>
            <input
              type="range"
              min={0.5}
              max={1.5}
              step={0.05}
              value={options.rainfall_factor}
              onChange={(event) =>
                setOptions({ ...options, rainfall_factor: Number(event.target.value) })
              }
              className="w-full accent-[#5fa887]"
            />
          </div>
          <button type="button" className="btn-primary w-full" onClick={run} disabled={busy}>
            {busy ? "Sampling…" : "Run Monte Carlo"}
          </button>
          <p className="text-[10px] leading-relaxed text-slate-600">
            Independent triangular draws, seeded for reproducibility. Baseline is current land use with
            zero net change.
          </p>
          {error ? <p className="text-[11px] text-signal-red">{error}</p> : null}
        </div>
      </Panel>

      <div className="space-y-4 xl:col-span-2">
        {!result ? (
          <Panel>
            <EmptyState
              title="No scenario run yet"
              detail="Choose an alternative and run the Monte Carlo engine to see indicator distributions, uncertainty bands and parameter sensitivity."
            />
          </Panel>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              {result.indicators.map((indicator) => (
                <div key={indicator.key} className="panel p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="text-xs text-slate-300">{indicator.label}</div>
                      <div className="font-mono text-[9px] uppercase tracking-wider text-slate-600">
                        {indicator.unit} · {indicator.direction_good === "higher" ? "higher better" : "lower better"}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="font-display text-2xl text-slate-100">
                        {signed(indicator.delta_median)}
                      </div>
                      <div className="font-mono text-[9px] text-slate-600">
                        [{indicator.delta_p05.toFixed(1)}, {indicator.delta_p95.toFixed(1)}]
                      </div>
                    </div>
                  </div>
                  <p className="mt-2 border-t border-ink-800 pt-2 text-[9px] leading-relaxed text-slate-600">
                    {indicator.provenance}
                  </p>
                </div>
              ))}
            </div>

            <Panel title="Parameter sensitivity" subtitle="Spearman rank correlation with the composite outcome">
              <div className="space-y-2 p-4">
                {result.sensitivity.map((item) => (
                  <div key={item.parameter} className="flex items-center gap-3">
                    <span className="w-52 shrink-0 text-[10px] text-slate-500">{item.label}</span>
                    <div className="relative h-2 flex-1 rounded-full bg-ink-800">
                      <div
                        className={`absolute top-0 h-full rounded-full ${
                          item.rank_correlation >= 0 ? "bg-moss-500/70" : "bg-signal-red/60"
                        }`}
                        style={{
                          left: item.rank_correlation >= 0 ? "50%" : `${50 - item.importance * 50}%`,
                          width: `${item.importance * 50}%`,
                        }}
                      />
                      <div className="absolute left-1/2 top-[-2px] h-3 w-px bg-ink-600" />
                    </div>
                    <span className="w-12 text-right font-mono text-[10px] text-slate-500">
                      {item.rank_correlation.toFixed(2)}
                    </span>
                  </div>
                ))}
              </div>
            </Panel>

            <Panel title="Limitations of this run">
              <ul className="space-y-1.5 p-4">
                {result.limitations.map((limit) => (
                  <li key={limit} className="text-[10px] leading-relaxed text-slate-500">
                    · {limit}
                  </li>
                ))}
              </ul>
            </Panel>
          </>
        )}
      </div>
    </div>
  );
}

function NumberField({
  label,
  value,
  onChange,
  min,
  max,
  step = 1,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  min?: number;
  max?: number;
  step?: number;
}) {
  return (
    <div>
      <label className="label">{label}</label>
      <input
        type="number"
        value={value}
        min={min}
        max={max}
        step={step}
        onChange={(event) => onChange(Number(event.target.value))}
        className="input"
      />
    </div>
  );
}

function ComparisonLab({ analysis }: { analysis: AnalysisOut }) {
  const [result, setResult] = useState<ComparisonResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [iterations, setIterations] = useState(600);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      setResult(
        await api.compare(analysis.id, {
          analysis_id: analysis.id,
          area_ha: 1000,
          years: analysis.time_horizon_years,
          iterations,
          seed: 42,
        })
      );
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <Panel title="Pareto comparison" subtitle="Five objectives; no single recommendation is implied">
        <div className="flex flex-wrap items-end gap-3 p-4">
          <NumberField label="Iterations per alternative" value={iterations} min={100} max={5000} step={100} onChange={setIterations} />
          <button type="button" className="btn-primary" onClick={run} disabled={busy}>
            {busy ? "Comparing…" : "Compare four alternatives"}
          </button>
          <p className="max-w-xl text-[10px] leading-relaxed text-slate-600">
            Objectives: carbon gain ↑, dry-season flow ↑, flood peak reduction ↑, biodiversity ↑, cost ↓.
            Pareto efficiency is computed only over these demo indicators.
          </p>
        </div>
        {error ? <p className="px-4 pb-3 text-[11px] text-signal-red">{error}</p> : null}
      </Panel>

      {result && (
        <>
          <div className="panel p-4">
            <div className="eyebrow mb-1.5">Trade-off summary</div>
            <p className="text-xs leading-relaxed text-slate-300">{result.trade_off_summary}</p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-ink-700">
                  <th className="table-head px-4 py-2">Alternative</th>
                  {Object.values(result.objective_labels).map((label) => (
                    <th key={label} className="table-head px-3 py-2 text-right">
                      {label}
                    </th>
                  ))}
                  <th className="table-head px-4 py-2 text-right">Pareto</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-800/60">
                {result.alternatives.map((alternative) => (
                  <tr key={alternative.key} className="hover:bg-ink-850/40">
                    <td className="px-4 py-3">
                      <div className="text-slate-200">{alternative.label}</div>
                      <div className="mt-0.5 text-[10px] text-slate-600">{alternative.description}</div>
                    </td>
                    {Object.keys(result.objective_labels).map((key) => (
                      <td key={key} className="px-3 py-3 text-right font-mono text-[11px] text-slate-300">
                        {alternative.objectives[key]?.toFixed(1)}
                        <div className="text-[9px] text-slate-600">
                          {alternative.uncertainty[key]
                            ? `[${alternative.uncertainty[key].p05?.toFixed(1)}, ${alternative.uncertainty[key].p95?.toFixed(1)}]`
                            : ""}
                        </div>
                      </td>
                    ))}
                    <td className="px-4 py-3 text-right">
                      {alternative.is_pareto_efficient ? (
                        <Tag tone="moss">Pareto</Tag>
                      ) : (
                        <span className="text-[10px] text-slate-600">dominated</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {result.assumptions.map((assumption) => (
              <div key={assumption} className="rounded-lg border border-ink-700/60 bg-ink-900/40 p-3 text-[10px] leading-relaxed text-slate-500">
                {assumption}
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

function Assumptions({ analysis }: { analysis: AnalysisOut }) {
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Panel title="Intervention description">
        <p className="whitespace-pre-wrap p-5 text-xs leading-relaxed text-slate-400">
          {analysis.intervention_text}
        </p>
      </Panel>
      <Panel title="Assumptions carried into discovery">
        <ol className="space-y-2 p-5">
          {analysis.assumptions.map((assumption, index) => (
            <li key={assumption} className="flex gap-2 text-[11px] leading-relaxed text-slate-400">
              <span className="font-mono text-[10px] text-slate-600">{index + 1}.</span>
              {assumption}
            </li>
          ))}
        </ol>
      </Panel>
      <Panel title="Extracted structure">
        <div className="space-y-3 p-5">
          <StructureRow label="Intended benefits" values={analysis.intended_benefits} />
          <StructureRow label="Ecosystems" values={analysis.ecosystems} />
          <StructureRow label="Environmental variables" values={analysis.environmental_variables} />
          <StructureRow label="Affected populations" values={analysis.affected_populations} />
        </div>
      </Panel>
      <Panel title="Provenance">
        <div className="space-y-2 p-5 font-mono text-[10px] text-slate-500">
          <div>analysis · {analysis.id}</div>
          <div>extraction · {analysis.extraction_mode}</div>
          <div>graph entry · {analysis.matched_intervention_node_id ?? "unmatched"}</div>
          <div>created · {formatDate(analysis.created_at)}</div>
          <div>last run · {analysis.last_run_at ? formatDate(analysis.last_run_at) : "never"}</div>
          <div className="pt-2 text-slate-600">
            Evidence graph edges cite real metadata records, but relationship curation is demo work and
            requires expert validation.
          </div>
        </div>
      </Panel>
    </div>
  );
}

function StructureRow({ label, values }: { label: string; values: string[] }) {
  return (
    <div>
      <div className="eyebrow mb-1">{label}</div>
      <div className="flex flex-wrap gap-1.5">
        {values.length === 0 ? (
          <span className="text-[10px] text-slate-600">None extracted</span>
        ) : (
          values.map((value) => <Tag key={value}>{value}</Tag>)
        )}
      </div>
    </div>
  );
}
