import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import type {
  AlternativeSummary,
  AnalysisDraft,
  DashboardResponse,
  DocumentSummary,
  NepalSite,
  PathwayOut,
  SystemStatus,
} from "../lib/types";

const FALLBACK_SITES: NepalSite[] = [
  {
    id: "kavre",
    name: "Kavre / Middle Hills",
    lat: 27.525,
    lon: 85.598,
    theme: "Community forest and dry-season water",
    note: "Flagship demo: contested forest-water trade-off on degraded mid-hill slopes.",
  },
  {
    id: "karnali",
    name: "Karnali Basin",
    lat: 29.05,
    lon: 82.35,
    theme: "Hydropower and river connectivity",
    note: "Run-of-river cascade scenario; sediment and flow regimes unmeasured locally.",
  },
  {
    id: "terai",
    name: "Terai floodplain",
    lat: 26.65,
    lon: 87.0,
    theme: "Flood infrastructure and transferred risk",
    note: "Embankment reinforcement scenario; downstream risk transfer is the key concern.",
  },
  {
    id: "kathmandu",
    name: "Kathmandu Valley",
    lat: 27.7172,
    lon: 85.324,
    theme: "Urban heat and green infrastructure",
    note: "Urban cooling scenario supported by the intervention taxonomy.",
  },
  {
    id: "gandaki",
    name: "Gandaki Basin",
    lat: 28.1,
    lon: 84.0,
    theme: "Watershed restoration",
    note: "Integrated watershed restoration alternative available in the scenario lab.",
  },
];

const SITE_PINS = [
  { x: 168, y: 136, color: "#0284C7" },
  { x: 322, y: 150, color: "#2D6A4F" },
  { x: 428, y: 188, color: "#C84B31" },
  { x: 465, y: 210, color: "#D97706" },
  { x: 540, y: 268, color: "#2D6A4F" },
];

const CLASS_TONES: Record<string, string> = {
  empirically_supported_chain:
    "border-moss/40 bg-moss/10 text-moss dark:text-emerald-400",
  indirectly_supported:
    "border-moss/40 bg-moss/10 text-moss dark:text-emerald-400",
  hypothesis_requiring_verification:
    "border-amberochre/40 bg-amberochre/10 text-amberochre",
  contested_transferability:
    "border-terracotta/40 bg-terracotta/10 text-terracotta",
};

function classTone(classification: string) {
  return (
    CLASS_TONES[classification] ??
    "border-amberochre/40 bg-amberochre/10 text-amberochre"
  );
}

function humanise(value: string) {
  return value.replace(/_/g, " ");
}

function formatCount(value: number | undefined, fallback: string) {
  return typeof value === "number" ? value.toLocaleString() : fallback;
}

function counterevidenceLine(items: Record<string, unknown>[]): string {
  if (!items.length) return "No counterevidence recorded. Absence is not confirmation.";
  const first = items[0];
  for (const key of ["note", "summary", "text", "description", "claim", "excerpt"]) {
    const value = first[key];
    if (typeof value === "string" && value.trim()) return value;
  }
  const joined = Object.values(first)
    .filter((value): value is string => typeof value === "string")
    .join(" ");
  return joined || "A contradiction record exists for this pathway.";
}

export default function Landing() {
  const [labMode, setLabMode] = useState<boolean>(() => {
    try {
      return localStorage.getItem("paradox-theme") === "lab";
    } catch {
      return false;
    }
  });
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [alternatives, setAlternatives] = useState<AlternativeSummary[]>([]);
  const [pathways, setPathways] = useState<PathwayOut[]>([]);
  const [selectedPathway, setSelectedPathway] = useState(0);
  const [selectedSite, setSelectedSite] = useState(0);
  const [check, setCheck] = useState<{
    state: "idle" | "running" | "ok" | "error";
    mode?: string;
    detail?: string;
  }>({ state: "idle" });
  const [cliTab, setCliTab] = useState<"local" | "provider">("local");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const root = document.documentElement;
    root.classList.add("landing-active");
    root.classList.toggle("dark", labMode);
    try {
      localStorage.setItem("paradox-theme", labMode ? "lab" : "field");
    } catch {
      /* storage may be unavailable */
    }
    return () => {
      root.classList.remove("landing-active");
    };
  }, [labMode]);

  useEffect(() => {
    Promise.allSettled([
      api.dashboard(),
      api.systemStatus(),
      api.documents(),
      api.alternatives(),
    ]).then(([dashboardResult, statusResult, documentsResult, alternativesResult]) => {
      if (dashboardResult.status === "fulfilled") setDashboard(dashboardResult.value);
      if (statusResult.status === "fulfilled") setStatus(statusResult.value);
      if (documentsResult.status === "fulfilled") setDocuments(documentsResult.value.items);
      if (alternativesResult.status === "fulfilled")
        setAlternatives(alternativesResult.value.alternatives);
    });
  }, []);

  const leadAnalysisId = dashboard?.recent_discoveries[0]?.analysis_id;
  useEffect(() => {
    if (!leadAnalysisId) return;
    let live = true;
    api
      .pathways(leadAnalysisId)
      .then((items) => {
        if (live) {
          setPathways([...items].sort((a, b) => b.score - a.score));
          setSelectedPathway(0);
        }
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [leadAnalysisId]);

  const sites = dashboard?.nepal_sites?.length ? dashboard.nepal_sites : FALLBACK_SITES;
  const site = sites[Math.min(selectedSite, sites.length - 1)];
  const activePathway = pathways[Math.min(selectedPathway, Math.max(pathways.length - 1, 0))];
  const leadLinks = leadAnalysisId ? `/analyses/${leadAnalysisId}` : "/dashboard";
  const uploads = documents.filter((document) => !document.is_demo);
  const demoDocuments = documents.filter((document) => document.is_demo);
  const hasProvider = status?.llm_mode === "provider";

  const snippets = useMemo(
    () => ({
      local: `# Terminal 1 — API, seeded SQLite, demo analyses
cd backend
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000

# Terminal 2 — public site on http://localhost:5173
cd frontend
npm install
npm run dev`,
      provider: `# Optional: attach an OpenAI-compatible model
PARADOX_LLM_BASE_URL=https://<provider>/v1
PARADOX_LLM_MODEL=${status?.llm_model || "your-model-id"}
PARADOX_LLM_API_KEY=<key>

# Probe schema-valid extraction before using it
python scripts\\check_llm.py`,
    }),
    [status?.llm_model]
  );

  async function runProviderCheck() {
    setCheck({ state: "running" });
    const started = performance.now();
    try {
      const draft: AnalysisDraft = await api.extractAnalysis({
        intervention_text:
          "Restore 400 hectares of degraded community forest in Kavre with mixed native broadleaf species to improve dry-season water availability and reduce landslide risk. Community forest user groups manage the plantation under a 20-year plan.",
        location: "Kavre, Nepal",
        time_horizon_years: 20,
      });
      const elapsed = Math.round(performance.now() - started);
      setCheck({
        state: "ok",
        mode: draft.extraction_mode,
        detail: `${humanise(draft.intervention_type)} · confidence ${(draft.confidence * 100).toFixed(0)}% · ${elapsed} ms`,
      });
    } catch (error) {
      setCheck({ state: "error", detail: (error as Error).message });
    }
  }

  async function copySnippet() {
    try {
      await navigator.clipboard.writeText(snippets[cliTab]);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="landing-root min-h-screen">
      <header className="landing-hairline-b sticky top-0 z-40 bg-[var(--bg-canvas)]/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <Link to="/" className="group flex items-center gap-3">
            <div className="relative flex h-8 w-8 items-center justify-center rounded-lg border border-moss/30 bg-moss/10">
              <span className="node-ping absolute h-3.5 w-3.5 rounded-full bg-moss/30" />
              <svg className="h-4 w-4 text-moss" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="6" cy="6" r="2" fill="currentColor" />
                <circle cx="18" cy="8" r="2" />
                <circle cx="15" cy="18" r="2" stroke="#D97706" />
                <path d="M8 6.6L16 7.6" />
                <path d="M17 10L15.6 16" stroke="#D97706" strokeDasharray="2.5 2.5" />
              </svg>
            </div>
            <div>
              <span className="font-mono text-sm font-semibold tracking-wider">PARADOX</span>
              <span className="ml-2 rounded bg-moss/10 px-1.5 py-0.5 text-[11px] font-mono text-moss dark:text-emerald-400">
                v0.1
              </span>
            </div>
          </Link>

          <nav className="hidden items-center gap-7 text-sm font-medium text-[var(--text-secondary)] lg:flex">
            <a href="#stance" className="transition-colors hover:text-[var(--text-primary)]">
              How it reads
            </a>
            <a href="#workbench" className="transition-colors hover:text-[var(--text-primary)]">
              Instruments
            </a>
            <a href="#sites" className="transition-colors hover:text-[var(--text-primary)]">
              Field sites
            </a>
            <a href="#quickstart" className="transition-colors hover:text-[var(--text-primary)]">
              Run it
            </a>
          </nav>

          <div className="flex items-center gap-2.5 sm:gap-3">
            <button
              type="button"
              onClick={() => setLabMode((value) => !value)}
              aria-pressed={labMode}
              className="landing-surface flex items-center gap-2 rounded-full px-3 py-1.5 font-mono text-xs transition hover:border-moss/50"
            >
              <span className={`h-2 w-2 rounded-full ${labMode ? "bg-glacier" : "bg-amberochre"}`} />
              {labMode ? "Lab mode" : "Field mode"}
            </button>
            <Link
              to="/dashboard"
              className="flex items-center gap-1.5 rounded-xl bg-moss px-3.5 py-2 text-xs font-medium text-white shadow-sm transition hover:bg-moss-light sm:text-sm"
            >
              Open workbench
              <span aria-hidden>→</span>
            </Link>
          </div>
        </div>
      </header>

      <section className="landing-hairline-b relative overflow-hidden">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-y-0 right-0 hidden w-1/2 opacity-70 lg:block"
        >
          <svg viewBox="0 0 700 700" className="h-full w-full">
            <g fill="none" stroke="var(--contour-stroke)" strokeWidth="1.5">
              <path d="M 170 90 Q 380 20, 610 190 T 700 520 Q 540 690, 300 600 T 60 380 Q 40 190, 170 90 Z" />
              <path d="M 220 130 Q 400 70, 590 220 T 660 500 Q 520 640, 330 565 T 120 390 Q 100 220, 220 130 Z" />
              <path d="M 270 175 Q 420 125, 565 250 T 610 475 Q 500 585, 355 525 T 180 400 Q 165 265, 270 175 Z" />
            </g>
          </svg>
        </div>

        <div className="relative z-10 mx-auto grid w-full max-w-7xl grid-cols-1 items-center gap-12 px-4 py-14 sm:px-6 lg:grid-cols-12 lg:px-8 lg:py-24">
          <div className="space-y-6 lg:col-span-7">
            <div className="landing-surface inline-flex flex-wrap items-center gap-2 rounded-full px-3 py-1 font-mono text-xs text-[var(--text-secondary)]">
              <span className="h-2 w-2 rounded-full bg-moss" />
              <span>CONSEQUENCE ANALYSIS</span>
              <span className="text-[var(--text-muted)]">·</span>
              <span className="font-medium text-amberochre">NEPAL REFERENCE WORKSPACE</span>
            </div>

            <h1 className="max-w-3xl font-serif text-4xl font-medium leading-[1.05] tracking-tight sm:text-5xl lg:text-[64px]">
              An intervention is a <span className="italic text-moss dark:text-emerald-400">beginning</span>,
              not a result.
            </h1>

            <p className="max-w-2xl text-base leading-relaxed text-[var(--text-secondary)] sm:text-lg">
              PARADOX reads the evidence base, draws bounded causal chains outward from a proposal, and
              surfaces the downstream consequences the plan leaves out. Every hop carries its source, its
              confidence and its contradictions.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <Link
                to="/dashboard"
                className="flex items-center gap-2 rounded-xl bg-slateink px-5 py-3 text-sm font-medium text-white shadow-md transition hover:opacity-95 dark:bg-alabaster dark:text-slateink"
              >
                Enter the workbench
                <span aria-hidden>→</span>
              </Link>
              <Link
                to={leadLinks}
                className="landing-surface flex items-center gap-2 rounded-xl px-5 py-3 text-sm font-medium transition hover:border-moss/60"
              >
                Inspect the lead analysis
                <span className="font-mono text-xs text-[var(--text-muted)]">↗</span>
              </Link>
            </div>

            <div className="landing-surface mt-3 flex flex-col gap-3 rounded-2xl p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--text-muted)]">
                  <span>Live pipeline</span>
                  <span className={`h-1.5 w-1.5 rounded-full ${hasProvider ? "bg-moss" : "bg-amberochre"}`} />
                  <span className={hasProvider ? "text-moss dark:text-emerald-400" : "text-amberochre"}>
                    {hasProvider ? "provider attached" : "deterministic local"}
                  </span>
                  {status?.llm_model ? (
                    <span className="rounded bg-[var(--bg-subtle)] px-1.5 py-0.5 text-[var(--text-secondary)]">
                      {status.llm_model}
                    </span>
                  ) : null}
                </div>
                <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
                  {check.state === "idle"
                    ? "Draft extraction, library answers and upload edges route through this pipeline when a provider is set."
                    : check.state === "running"
                      ? "Calling the configured provider on a Kavre restoration brief…"
                      : check.state === "error"
                        ? check.detail
                        : `${check.mode} · ${check.detail}`}
                </p>
              </div>
              <button
                type="button"
                onClick={runProviderCheck}
                disabled={check.state === "running"}
                className="shrink-0 rounded-lg border border-moss/40 bg-moss/10 px-3 py-2 text-xs font-medium text-moss transition hover:bg-moss/15 disabled:opacity-60 dark:text-emerald-400"
              >
                {check.state === "running" ? "Running…" : "Prove it's live"}
              </button>
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="landing-surface overflow-hidden rounded-2xl shadow-xl">
              <div className="landing-hairline-b flex items-center justify-between gap-2 px-5 py-3">
                <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--text-muted)]">
                  Consequence receipt
                </span>
                <div className="flex items-center gap-1">
                  {[0, 1, 2].map((index) => (
                    <button
                      key={index}
                      type="button"
                      onClick={() => setSelectedPathway(index)}
                      disabled={!pathways[index]}
                      aria-label={`Show pathway ${index + 1}`}
                      className={`h-6 w-6 rounded font-mono text-[10px] transition ${
                        selectedPathway === index
                          ? "bg-slateink text-white dark:bg-alabaster dark:text-slateink"
                          : "landing-subtle text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                      } disabled:opacity-40`}
                    >
                      {String(index + 1).padStart(2, "0")}
                    </button>
                  ))}
                </div>
              </div>

              {activePathway ? (
                <div className="space-y-4 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span
                      className={`rounded border px-2 py-0.5 font-mono text-[10px] font-semibold ${classTone(activePathway.classification)}`}
                    >
                      {humanise(activePathway.classification).toUpperCase()}
                    </span>
                    <span className="font-mono text-xs">
                      index <strong>{activePathway.score.toFixed(1)}</strong>
                    </span>
                  </div>

                  <Chain
                    name={activePathway.name}
                    inferred={activePathway.edges.map((edge) => edge.is_inferred)}
                  />

                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[10px] text-[var(--text-muted)]">
                    <span>{activePathway.hops} hops</span>
                    <span>·</span>
                    <span>
                      {activePathway.edges.filter((edge) => edge.is_inferred).length} inferred /{" "}
                      {activePathway.edges.length} edges
                    </span>
                    <span>·</span>
                    <span>{activePathway.counterevidence.length} contradiction notes</span>
                  </div>

                  <div className="space-y-2 border-t border-[var(--border-hairline)] pt-3">
                    {Object.entries(activePathway.factor_scores)
                      .slice(0, 4)
                      .map(([key, value]) => (
                        <div key={key} className="font-mono text-[10px]">
                          <div className="mb-1 flex justify-between gap-2">
                            <span className="text-[var(--text-secondary)]">{humanise(key)}</span>
                            <span className="font-semibold">{value.toFixed(2)}</span>
                          </div>
                          <div className="h-1 w-full overflow-hidden rounded-full bg-black/10 dark:bg-white/10">
                            <div
                              className="h-full rounded-full bg-moss"
                              style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%` }}
                            />
                          </div>
                        </div>
                      ))}
                  </div>

                  <div className="rounded-lg border border-terracotta/30 bg-terracotta/10 p-3 text-[11px] leading-relaxed text-[var(--text-secondary)]">
                    <span className="font-mono font-semibold text-terracotta">Counterevidence · </span>
                    {counterevidenceLine(activePathway.counterevidence)}
                  </div>

                  <Link
                    to={leadLinks}
                    className="inline-flex items-center gap-1 font-mono text-[11px] text-moss underline underline-offset-2 hover:text-moss-light dark:text-emerald-400"
                  >
                    Open the full pathway record →
                  </Link>
                </div>
              ) : (
                <div className="space-y-3 p-5">
                  <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                    The lead analysis is still loading its candidate pathways. The receipt shows the
                    highest-ranked chain from the live API, not a canned example.
                  </p>
                  <div className="landing-subtle rounded-lg p-3 font-mono text-[11px] text-[var(--text-muted)]">
                    awaiting /api/analyses/…/pathways
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      <section id="stance" className="landing-hairline-b py-16 lg:py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 gap-10 lg:grid-cols-12">
            <div className="space-y-4 lg:col-span-4">
              <div className="font-mono text-xs uppercase tracking-[0.2em] text-moss dark:text-emerald-400">
                The honesty contract
              </div>
              <h2 className="font-serif text-3xl font-medium leading-tight sm:text-4xl">
                A receipt for every arrow.
              </h2>
              <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                PARADOX keeps three things apart: what the literature measured, what the model assumes,
                and what the graph infers. Nothing below is a marketing figure — the counters read the
                live workspace.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 lg:col-span-8">
              <div className="landing-surface rounded-2xl p-5">
                <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-moss dark:text-emerald-400">
                  Measured
                </div>
                <div className="mt-2 font-mono text-3xl font-semibold">
                  {formatCount(status?.document_count, "—")}
                </div>
                <div className="mt-1 text-xs font-medium">indexed records</div>
                <p className="mt-3 text-[11px] leading-relaxed text-[var(--text-secondary)]">
                  DOI-backed abstracts and uploads, split into page-anchored chunks. Excerpts stay tied
                  to the relationship they support.
                </p>
              </div>
              <div className="landing-surface rounded-2xl p-5">
                <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-glacier">
                  Modelled
                </div>
                <div className="mt-2 font-mono text-3xl font-semibold">σ · N</div>
                <div className="mt-1 text-xs font-medium">seeded, not calibrated</div>
                <p className="mt-3 text-[11px] leading-relaxed text-[var(--text-secondary)]">
                  Monte Carlo bands come from demo parameter ranges. They communicate dispersion, not a
                  forecast of a specific catchment.
                </p>
              </div>
              <div className="landing-surface rounded-2xl p-5">
                <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-amberochre">
                  Inferred
                </div>
                <div className="mt-2 font-mono text-3xl font-semibold text-amberochre">
                  {formatCount(status?.inferred_edge_count, "—")}
                </div>
                <div className="mt-1 text-xs font-medium">flagged bridges</div>
                <p className="mt-3 text-[11px] leading-relaxed text-[var(--text-secondary)]">
                  Edges with no direct citation are dashed, labelled and never counted as documented
                  evidence. {formatCount(status?.relationship_count, "—")} relationships in total.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section id="workbench" className="landing-hairline-b bg-[var(--bg-surface)] py-16 lg:py-24">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="mb-10 flex flex-wrap items-end justify-between gap-4">
            <div className="max-w-2xl space-y-3">
              <div className="font-mono text-xs uppercase tracking-[0.2em] text-[var(--text-muted)]">
                Inside the bench
              </div>
              <h2 className="font-serif text-3xl font-medium sm:text-4xl">
                One workspace, four instruments.
              </h2>
              <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                This page is the façade. The workbench behind it turns literature, graph edges and
                seeded simulations into records you can reopen, contest and export.
              </p>
            </div>
            <Link
              to="/dashboard"
              className="landing-surface rounded-xl px-4 py-2 font-mono text-xs transition hover:border-moss/60"
            >
              Open all instruments →
            </Link>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <InstrumentCard
              index="01"
              title="Unknown pathway discovery"
              description="Bounded enumeration up to five hops from the intervention, ranked by a seven-factor index. The score orders candidate hypotheses; it is not a probability."
              stat={
                pathways.length
                  ? `${pathways.length} live pathways in the lead analysis`
                  : "awaiting the lead analysis"
              }
              detail={
                activePathway
                  ? `Top class: ${humanise(activePathway.classification)}`
                  : "Max 5 hops · candidate cap 40"
              }
              tone="moss"
              to={leadLinks}
            />
            <InstrumentCard
              index="02"
              title="Provenance library"
              description="Every edge resolves to a document, a page and a verbatim excerpt. Uploads record whether relationships came from the configured model or the local rule extractor."
              stat={`${documents.length} records · ${uploads.length} uploads · ${demoDocuments.length} curated`}
              detail={documents[0]?.title ?? "Upload a PDF, CSV or text file"}
              tone="blue"
              to="/evidence"
            />
            <InstrumentCard
              index="03"
              title="Scenario lab"
              description="Seeded Monte Carlo with dispersion controls, percentile bands and sensitivity ranks for each indicator. Runs are reproducible from the stored seed."
              stat="Multi-draw simulation · stored seed"
              detail="Demo parameter ranges; not site-calibrated"
              tone="amber"
              to={leadLinks}
            />
            <InstrumentCard
              index="04"
              title="Trade-off comparison"
              description="Five-objective comparison across alternatives with Pareto membership returned explicitly. No automated winner is declared; trade-offs stay on the record."
              stat={`${alternatives.length} alternatives loaded`}
              detail={alternatives[0]?.label ?? "Alternative catalogue from the API"}
              tone="terracotta"
              to={leadLinks}
            />
          </div>
        </div>
      </section>

      <section id="sites" className="landing-hairline-b py-16 lg:py-24">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="mb-10 flex flex-wrap items-end justify-between gap-4">
            <div className="max-w-2xl space-y-3">
              <div className="font-mono text-xs uppercase tracking-[0.2em] text-moss dark:text-emerald-400">
                Field sites
              </div>
              <h2 className="font-serif text-3xl font-medium sm:text-4xl">
                Five zones, five different ways to be wrong.
              </h2>
            </div>
            <p className="font-mono text-xs text-[var(--text-muted)]">
              Reference sites · not calibrated study areas
            </p>
          </div>

          <div className="grid grid-cols-1 items-stretch gap-6 lg:grid-cols-12">
            <div className="landing-surface flex flex-col justify-between gap-5 rounded-2xl p-6 lg:col-span-5">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-amberochre">
                    Site {String(selectedSite + 1).padStart(2, "0")} / {String(sites.length).padStart(2, "0")}
                  </span>
                  <span className="font-mono text-[11px] text-[var(--text-muted)]">
                    {site.lat.toFixed(2)}°N, {site.lon.toFixed(2)}°E
                  </span>
                </div>
                <h3 className="mt-2 font-serif text-2xl font-medium">{site.name}</h3>
                <div className="mt-1 font-mono text-[11px] text-moss dark:text-emerald-400">
                  {site.theme}
                </div>
                <p className="mt-3 text-sm leading-relaxed text-[var(--text-secondary)]">{site.note}</p>
              </div>

              <div className="space-y-2">
                {sites.map((item, index) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setSelectedSite(index)}
                    className={`flex w-full items-center justify-between gap-3 rounded-xl border px-3 py-2 text-left text-xs transition ${
                      selectedSite === index
                        ? "border-moss bg-moss/5"
                        : "border-[var(--border-hairline)] hover:border-moss/50"
                    }`}
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <span
                        className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                          selectedSite === index ? "bg-moss" : "bg-[var(--text-muted)]"
                        }`}
                      />
                      <span className="truncate font-medium">{item.name}</span>
                    </span>
                    <span className="shrink-0 font-mono text-[10px] text-[var(--text-muted)]">
                      {item.theme.split(" ").slice(0, 2).join(" ")}
                    </span>
                  </button>
                ))}
              </div>
            </div>

            <div className="landing-subtle relative overflow-hidden rounded-2xl p-4 sm:p-6 lg:col-span-7">
              <svg viewBox="0 0 700 360" className="h-auto w-full">
                <g fill="none" stroke="var(--contour-stroke)" strokeWidth="1.5">
                  <path d="M 45 95 Q 190 60, 350 135 T 655 235 Q 625 310, 480 295 T 165 215 Q 55 180, 45 95 Z" />
                  <path d="M 85 110 Q 210 85, 355 150 T 620 240 Q 590 290, 465 275 T 185 205 Q 95 170, 85 110 Z" />
                  <path d="M 130 128 Q 235 110, 360 165 T 580 245 Q 550 272, 445 258 T 215 195 Q 135 165, 130 128 Z" />
                </g>
                <path
                  d="M 52 92 L 155 72 L 245 118 L 348 124 L 442 162 L 548 175 L 648 192 L 638 282 L 520 288 L 415 262 L 295 238 L 168 198 L 62 152 Z"
                  fill="rgba(45, 106, 79, 0.07)"
                  stroke="#2D6A4F"
                  strokeWidth="2"
                  strokeLinejoin="round"
                />
                <text x="278" y="108" fill="currentColor" fillOpacity="0.32" fontFamily="JetBrains Mono" fontSize="10">
                  HIGH HIMALAYA
                </text>
                <text x="318" y="178" fill="currentColor" fillOpacity="0.32" fontFamily="JetBrains Mono" fontSize="10">
                  MIDDLE HILLS
                </text>
                <text x="288" y="252" fill="currentColor" fillOpacity="0.32" fontFamily="JetBrains Mono" fontSize="10">
                  TERAI PLAINS
                </text>

                {SITE_PINS.map((pin, index) => {
                  const item = sites[index];
                  if (!item) return null;
                  const selected = selectedSite === index;
                  return (
                    <g
                      key={item.id}
                      onClick={() => setSelectedSite(index)}
                      className="cursor-pointer"
                      transform={`translate(${pin.x}, ${pin.y})`}
                    >
                      {selected ? <circle r="16" fill={pin.color} fillOpacity="0.2" className="node-ping" /> : null}
                      <circle
                        r={selected ? 8 : 6.5}
                        fill={pin.color}
                        stroke="#FFFFFF"
                        strokeWidth="2"
                      />
                      <text
                        x="13"
                        y="4"
                        fill={selected ? pin.color : "currentColor"}
                        fontFamily="JetBrains Mono"
                        fontSize="10"
                        fontWeight={selected ? 700 : 500}
                      >
                        {String(index + 1).padStart(2, "0")}. {item.name}
                      </text>
                    </g>
                  );
                })}
              </svg>
              <div className="absolute bottom-4 right-4 rounded-lg bg-[var(--bg-surface)]/90 px-2.5 py-1 font-mono text-[10px] text-[var(--text-muted)]">
                click a pin to inspect
              </div>
            </div>
          </div>
        </div>
      </section>

      <section id="quickstart" className="landing-hairline-b bg-[var(--bg-surface)] py-16 lg:py-24">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 items-start gap-10 lg:grid-cols-12">
            <div className="space-y-5 lg:col-span-5">
              <div className="font-mono text-xs uppercase tracking-[0.2em] text-[var(--text-muted)]">
                Run it yourself
              </div>
              <h2 className="font-serif text-3xl font-medium sm:text-4xl">Yours in two terminals.</h2>
              <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                The repository ships with a seeded SQLite workspace: 31 OpenAlex/Crossref records,
                curated graph edges and three Nepal analyses. No key is required for any of it.
              </p>
              <ul className="space-y-3 text-sm text-[var(--text-secondary)]">
                <li className="flex gap-3">
                  <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-moss" />
                  <span>
                    <strong className="font-medium text-[var(--text-primary)]">Local mode is complete.</strong>{" "}
                    Hash embeddings, rule extraction, extractive retrieval and seeded simulations all run
                    offline.
                  </span>
                </li>
                <li className="flex gap-3">
                  <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-glacier" />
                  <span>
                    <strong className="font-medium text-[var(--text-primary)]">Provider mode is visible.</strong>{" "}
                    Draft extraction, grounded answers and upload edges report the model that produced them.
                  </span>
                </li>
                <li className="flex gap-3">
                  <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-amberochre" />
                  <span>
                    <strong className="font-medium text-[var(--text-primary)]">Provenance is not optional.</strong>{" "}
                    Rejected citations fall back to extractive answers; unverifiable excerpts are dropped.
                  </span>
                </li>
              </ul>
            </div>

            <div className="landing-surface overflow-hidden rounded-2xl shadow-lg lg:col-span-7">
              <div className="landing-hairline-b flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                <div className="flex gap-1.5">
                  {([
                    ["local", "Local"],
                    ["provider", "Provider"],
                  ] as const).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setCliTab(key)}
                      className={`rounded-lg px-3 py-1 font-mono text-xs transition ${
                        cliTab === key ? "bg-moss text-white" : "landing-subtle hover:border-moss/40"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={copySnippet}
                  className="landing-surface rounded-lg px-3 py-1 font-mono text-xs transition hover:border-moss"
                >
                  {copied ? "Copied" : "Copy"}
                </button>
              </div>
              <pre className="overflow-x-auto bg-[#0F1419] p-5 font-mono text-xs leading-relaxed text-[#dbe4ee] sm:p-6 sm:text-[13px]">
                <code>{snippets[cliTab]}</code>
              </pre>
              <div className="landing-hairline-t px-4 py-3 font-mono text-[10px] text-[var(--text-muted)]">
                FastAPI · SQLite / PostgreSQL · React + Vite · optional OpenAI-compatible provider
              </div>
            </div>
          </div>
        </div>
      </section>

      <footer className="py-14">
        <div className="mx-auto max-w-7xl space-y-10 px-4 sm:px-6 lg:px-8">
          <div className="space-y-3 rounded-2xl border border-amberochre/35 bg-amberochre/5 p-6 sm:p-8">
            <div className="font-mono text-xs font-semibold uppercase tracking-[0.18em] text-amberochre">
              What this demo does not claim
            </div>
            <p className="text-xs leading-relaxed text-[var(--text-secondary)] sm:text-sm">
              Bibliographic records are real; graph relationships were curated from abstracts and have not
              been expert-validated. Inferred bridges are labelled and simulation ranges are demo
              estimates. None of it is a substitute for local measurement, hydrological modelling or
              institutional review. Do not use PARADOX for investment, permitting or safety-critical
              decisions without both.
            </p>
          </div>

          <div className="landing-hairline-t flex flex-col items-start justify-between gap-4 pt-4 font-mono text-xs text-[var(--text-muted)] sm:flex-row sm:items-center">
            <div className="flex items-center gap-3">
              <span className="font-semibold text-[var(--text-primary)]">PARADOX</span>
              <span>·</span>
              <span>Climate intervention consequence workbench</span>
            </div>
            <div className="flex flex-wrap items-center gap-5">
              <Link to="/methods" className="hover:text-[var(--text-primary)]">
                Methods
              </Link>
              <span>·</span>
              <Link to="/methods" className="hover:text-[var(--text-primary)]">
                Evaluation
              </Link>
              <span>·</span>
              <a href="/docs" className="hover:text-[var(--text-primary)]">
                API
              </a>
              <span>·</span>
              <span>MIT license (code)</span>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}

function Chain({ name, inferred }: { name: string; inferred: boolean[] }) {
  const segments = name.split(/\s*→\s*/).filter(Boolean);
  if (!segments.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {segments.map((segment, index) => (
        <span key={`${segment}-${index}`} className="flex items-center gap-1.5">
          <span
            className={`rounded-md border px-2 py-1 text-[11px] leading-tight ${
              index === segments.length - 1
                ? "border-terracotta/35 bg-terracotta/10 text-terracotta"
                : "border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--text-primary)]"
            }`}
          >
            {segment}
          </span>
          {index < segments.length - 1 ? (
            <span
              className={`font-mono text-[11px] ${
                inferred[index] ? "text-amberochre" : "text-moss dark:text-emerald-400"
              }`}
              title={inferred[index] ? "Inferred bridge" : "Documented edge"}
            >
              {inferred[index] ? "╌▶" : "──▶"}
            </span>
          ) : null}
        </span>
      ))}
    </div>
  );
}

function InstrumentCard({
  index,
  title,
  description,
  stat,
  detail,
  tone,
  to,
}: {
  index: string;
  title: string;
  description: string;
  stat: string;
  detail: string;
  tone: "moss" | "blue" | "amber" | "terracotta";
  to: string;
}) {
  const dot = {
    moss: "bg-moss",
    blue: "bg-glacier",
    amber: "bg-amberochre",
    terracotta: "bg-terracotta",
  }[tone];
  return (
    <Link
      to={to}
      className="landing-surface group flex flex-col justify-between gap-4 rounded-2xl p-6 transition hover:border-moss/50"
    >
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--text-muted)]">
            <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
            Instrument {index}
          </span>
          <span className="font-mono text-xs text-[var(--text-muted)] transition group-hover:translate-x-0.5 group-hover:text-moss">
            →
          </span>
        </div>
        <h3 className="font-serif text-xl font-medium">{title}</h3>
        <p className="text-xs leading-relaxed text-[var(--text-secondary)]">{description}</p>
      </div>
      <div className="landing-hairline-t flex flex-wrap items-center justify-between gap-2 pt-3">
        <span className="font-mono text-[11px] font-medium text-[var(--text-primary)]">{stat}</span>
        <span className="max-w-[60%] truncate font-mono text-[10px] text-[var(--text-muted)]" title={detail}>
          {detail}
        </span>
      </div>
    </Link>
  );
}
