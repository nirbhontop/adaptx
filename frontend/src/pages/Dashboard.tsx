import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { classificationTone, formatDate, formatDateTime, signed, titleCase } from "../lib/format";
import type { DashboardResponse } from "../lib/types";
import { ClassificationBadge, Tag } from "../components/Badges";
import { EmptyState, ErrorBanner, Loading, PageHeader, Panel } from "../components/Panels";

const toneRing: Record<string, string> = {
  positive: "text-[var(--tone-green)]",
  warning: "text-[var(--tone-amber)]",
  critical: "text-[var(--tone-red)]",
  neutral: "text-[var(--text-primary)]",
};

export default function Dashboard() {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .dashboard()
      .then(setData)
      .catch((err: Error) => setError(err.message));
  }, []);

  if (error) return <ErrorBanner message={error} />;
  if (!data) return <Loading label="Opening the evidence workspace" />;

  const topPathways = data.recent_discoveries.slice(0, 5);

  return (
    <div>
      <PageHeader
        eyebrow="Overview"
        title="Unknown consequences, surfaced with receipts."
        description="A climate-intervention research bench: retrieve evidence, traverse a labelled relationship graph, discover candidate pathways, then stress-test alternatives under uncertainty."
        actions={
          <Link to="/analyses/new" className="btn-primary">
            Start an analysis
          </Link>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {data.metrics.map((metric) => (
          <div key={metric.key} className="panel p-4 animate-rise">
            <div className="eyebrow mb-1.5">{metric.label}</div>
            <div
              className={`font-mono text-3xl font-semibold tracking-tight ${
                toneRing[metric.tone] ?? "text-[var(--text-primary)]"
              }`}
            >
              {metric.value}
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-slate-500">{metric.hint}</p>
          </div>
        ))}
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Panel
          className="xl:col-span-2"
          title="Candidate discoveries"
          subtitle="Composite ranking index, not a probability"
          actions={
            <Link to="/analyses" className="text-xs text-moss-400 hover:text-moss-400/80">
              All analyses →
            </Link>
          }
        >
          {topPathways.length === 0 ? (
            <EmptyState
              title="No pathways yet"
              detail="Create an analysis and run pathway discovery to populate candidate consequences."
            />
          ) : (
            <div className="divide-y divide-ink-800/70">
              {topPathways.map((pathway, index) => (
                <Link
                  key={pathway.id}
                  to={`/analyses/${pathway.analysis_id}#pathway-${pathway.id}`}
                  className="flex items-start gap-4 px-5 py-3.5 transition hover:bg-ink-850/60"
                >
                  <span className="mt-0.5 font-mono text-[10px] text-slate-600">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm text-slate-200">{pathway.name}</div>
                    <div className="mt-1 flex flex-wrap items-center gap-2">
                      <ClassificationBadge value={pathway.classification} />
                      <span className="text-[10px] text-slate-500">{pathway.analysis_title}</span>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="font-mono text-lg text-slate-100">{pathway.score.toFixed(1)}</div>
                    <div className="font-mono text-[9px] uppercase tracking-wider text-slate-600">
                      index
                    </div>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </Panel>

        <Panel title="Nepal research mode" subtitle="Reference sites, not calibrated study areas">
          <div className="space-y-1 p-3">
            {data.nepal_sites.map((site) => (
              <div
                key={site.id}
                className="rounded-lg border border-transparent px-3 py-2.5 transition hover:border-ink-700 hover:bg-ink-850/50"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-slate-200">{site.name}</span>
                  <span className="font-mono text-[9px] text-slate-600">
                    {site.lat.toFixed(2)}, {site.lon.toFixed(2)}
                  </span>
                </div>
                <div className="mt-0.5 text-[11px] text-moss-400/80">{site.theme}</div>
                <p className="mt-1 text-[10px] leading-relaxed text-slate-500">{site.note}</p>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Panel
          className="xl:col-span-2"
          title="Recent analyses"
          actions={
            <Link to="/analyses/new" className="text-xs text-moss-400 hover:text-moss-400/80">
              New analysis →
            </Link>
          }
        >
          {data.recent_analyses.length === 0 ? (
            <EmptyState title="No analyses" detail="The demo workspace seeds three Nepal-focused analyses." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-ink-800">
                    <th className="table-head px-5 py-2">Analysis</th>
                    <th className="table-head px-3 py-2">Type</th>
                    <th className="table-head px-3 py-2">Location</th>
                    <th className="table-head px-3 py-2 text-right">Pathways</th>
                    <th className="table-head px-5 py-2 text-right">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-800/60">
                  {data.recent_analyses.map((analysis) => (
                    <tr key={analysis.id} className="transition hover:bg-ink-850/40">
                      <td className="px-5 py-3">
                        <Link to={`/analyses/${analysis.id}`} className="text-slate-200 hover:text-moss-400">
                          {analysis.title}
                        </Link>
                      </td>
                      <td className="px-3 py-3 text-slate-400">{titleCase(analysis.intervention_type)}</td>
                      <td className="px-3 py-3 text-slate-400">{analysis.location}</td>
                      <td className="px-3 py-3 text-right font-mono text-slate-300">
                        {analysis.pathway_count}
                        <span className="text-slate-600"> / {analysis.supported_count} sup.</span>
                      </td>
                      <td className="px-5 py-3 text-right text-slate-500">{formatDate(analysis.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        <Panel title="Activity log">
          {data.activity.length === 0 ? (
            <EmptyState title="Quiet bench" detail="Activity appears as analyses, runs and reviews happen." />
          ) : (
            <ol className="space-y-0 px-5 py-3">
              {data.activity.slice(0, 8).map((item) => (
                <li key={item.id} className="relative border-l border-ink-700 py-2.5 pl-4">
                  <span className="absolute -left-[3px] top-4 h-1.5 w-1.5 rounded-full bg-moss-500/70" />
                  <div className="text-[11px] font-medium text-slate-300">{item.title}</div>
                  <div className="mt-0.5 text-[10px] leading-relaxed text-slate-500">{item.detail}</div>
                  <div className="mt-1 font-mono text-[9px] uppercase tracking-wider text-slate-600">
                    {formatDateTime(item.created_at)}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </Panel>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-3">
        <Panel className="lg:col-span-2" title="Integrity contract">
          <div className="grid gap-3 p-5 sm:grid-cols-2">
            {[
              ["Real bibliographic records", "Sources are OpenAlex/Crossref metadata with DOIs; abstracts are labelled demo evidence."],
              ["Labelled inference", "15 inferred bridges are visible, penalised and never presented as cited findings."],
              ["Explainable ranking", "Every pathway exposes factor scores, conditions, counterevidence and next checks."],
              ["Uncertainty shown", "Scenario medians carry p05–p95 bands; parameters are demo ranges, not local calibration."],
            ].map(([title, detail]) => (
              <div key={title} className="rounded-lg border border-ink-700/70 bg-ink-850/40 p-3">
                <div className="text-xs font-medium text-slate-200">{title}</div>
                <p className="mt-1 text-[11px] leading-relaxed text-slate-500">{detail}</p>
              </div>
            ))}
          </div>
        </Panel>
        <Panel title="Runtime mode">
          <div className="space-y-2 p-5">
            {Object.entries(data.mode).map(([key, value]) => (
              <div key={key} className="flex items-center justify-between text-xs">
                <span className="text-slate-500">{titleCase(key)}</span>
                <Tag tone={key === "extraction" ? "moss" : "neutral"}>{value}</Tag>
              </div>
            ))}
            <p className="pt-2 text-[10px] leading-relaxed text-slate-600">{data.data_notice}</p>
          </div>
        </Panel>
      </div>

      <div className="mt-5 rounded-xl border border-ink-700/60 bg-ink-900/40 px-5 py-4">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-1 font-mono text-[10px] uppercase tracking-wider text-slate-600">
          <span>Score = rank index, not probability</span>
          <span>Correlation ≠ causation</span>
          <span>Pathways are hypotheses</span>
          <span className="text-signal-violet">Inferred = unverified bridge</span>
        </div>
      </div>
    </div>
  );
}
