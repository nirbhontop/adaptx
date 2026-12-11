import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { formatDate, titleCase } from "../lib/format";
import type { AnalysisOut } from "../lib/types";
import { Tag } from "../components/Badges";
import { EmptyState, ErrorBanner, Loading, PageHeader } from "../components/Panels";

export default function Analyses() {
  const [items, setItems] = useState<AnalysisOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .analyses()
      .then((response) => setItems(response.items))
      .catch((err: Error) => setError(err.message));
  }, []);

  if (error) return <ErrorBanner message={error} />;
  if (!items) return <Loading label="Loading analyses" />;

  return (
    <div>
      <PageHeader
        eyebrow="Analyses"
        title="Intervention dossiers"
        description="Each dossier holds a structured intervention description, its assumptions, and the candidate consequence pathways discovered from the evidence graph."
        actions={
          <Link to="/analyses/new" className="btn-primary">
            New analysis
          </Link>
        }
      />

      {items.length === 0 ? (
        <div className="panel">
          <EmptyState
            title="No analyses yet"
            detail="Describe an intervention to extract a structured draft, then run pathway discovery."
            action={
              <Link to="/analyses/new" className="btn-primary">
                Start the first analysis
              </Link>
            }
          />
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {items.map((analysis, index) => (
            <Link
              key={analysis.id}
              to={`/analyses/${analysis.id}`}
              className="panel panel-hover animate-rise p-5"
              style={{ animationDelay: `${index * 40}ms` }}
            >
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Tag tone="moss">{titleCase(analysis.intervention_type)}</Tag>
                    <Tag>{analysis.location}</Tag>
                    {analysis.status === "analyzed" ? (
                      <Tag tone="blue">analyzed</Tag>
                    ) : (
                      <Tag tone="amber">{analysis.status}</Tag>
                    )}
                  </div>
                  <h2 className="mt-2.5 font-display text-xl leading-snug text-slate-100">
                    {analysis.title}
                  </h2>
                  <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-slate-500">
                    {analysis.summary || analysis.intervention_text}
                  </p>
                </div>
                <div className="shrink-0 text-right">
                  <div className="font-display text-3xl text-slate-100">{analysis.pathway_count}</div>
                  <div className="font-mono text-[9px] uppercase tracking-wider text-slate-600">
                    pathways
                  </div>
                  <div className="mt-1 font-mono text-[10px] text-signal-green">
                    {analysis.supported_pathway_count} supported
                  </div>
                </div>
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-ink-800 pt-3">
                <div className="flex flex-wrap gap-1">
                  {analysis.environmental_variables.slice(0, 3).map((variable) => (
                    <span key={variable} className="text-[10px] text-slate-500">
                      {variable}
                      <span className="px-1 text-slate-700">·</span>
                    </span>
                  ))}
                </div>
                <div className="font-mono text-[9px] uppercase tracking-wider text-slate-600">
                  {formatDate(analysis.created_at)} · {analysis.time_horizon_years}y horizon
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
