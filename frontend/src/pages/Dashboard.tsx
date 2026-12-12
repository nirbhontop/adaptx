import { Link, useNavigate } from "react-router-dom";
import NepalMap, { type MapSite, type MapTone } from "../components/NepalMap";
import { Icon, type IconName } from "../components/Icons";
import { ScoreBar } from "../components/charts";
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  InfoNote,
  LoadingState,
  PageHeader,
  SectionHeading,
  StatTile,
} from "../components/ui";
import { useApi, useDocumentTitle } from "../lib/hooks";
import { api } from "../lib/api";
import {
  categoryLabel,
  formatNumber,
  relativeTime,
  riskTone,
  statusLabel,
  statusTone,
  titleCase,
} from "../lib/format";
import type { DashboardMetric } from "../lib/types";

const METRIC_ICONS: Record<string, IconName> = {
  assessments: "folder",
  pathways: "graph",
  verification: "alert",
  evidence: "book",
  simulations: "flask",
};

const RISK_MAP_TONES: Record<string, MapTone> = {
  low: "green",
  moderate: "amber",
  high: "red",
  critical: "red",
};

function MetricTile({ metric }: { metric: DashboardMetric }) {
  return (
    <div className="card flex items-start gap-3 px-4 py-3.5">
      <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-[var(--surface-2)] text-[var(--text-2)]">
        <Icon name={METRIC_ICONS[metric.key] ?? "info"} size={14} />
      </span>
      <div className="min-w-0">
        <div className="eyebrow">{metric.label}</div>
        <div className="num mt-1.5 text-[1.45rem] font-semibold leading-none tracking-[-0.02em]">
          {formatNumber(metric.value)}
        </div>
        <div className="mt-1.5 text-[10.5px] leading-snug text-[var(--text-3)]" title={metric.hint}>
          {metric.hint}
        </div>
      </div>
    </div>
  );
}

export default function Dashboard() {
  useDocumentTitle("Dashboard");
  const navigate = useNavigate();
  const { data, loading, error, reload } = useApi(() => api.dashboard(), []);

  if (loading) {
    return (
      <div>
        <PageHeader title="Dashboard" description="Loading the adaptation workspace." />
        <LoadingState label="Loading workspace summary" rows={5} />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div>
        <PageHeader title="Dashboard" />
        <ErrorState message={error ?? "No dashboard data returned."} onRetry={reload} />
      </div>
    );
  }

  const riskByAnalysis = new Map(data.assessment_risks.map((risk) => [risk.analysis_id, risk]));
  const sites: MapSite[] = data.nepal_sites.map((site) => {
    const risk = site.analysis_id ? riskByAnalysis.get(site.analysis_id) : undefined;
    return {
      id: site.id,
      name: site.name,
      lat: site.lat,
      lon: site.lon,
      theme: site.theme,
      tone: risk ? (RISK_MAP_TONES[risk.level] ?? "primary") : "primary",
      analysisId: site.analysis_id,
    };
  });

  const pathwayMetric = data.metrics.find((metric) => metric.key === "pathways");

  return (
    <div>
      <PageHeader
        eyebrow="Nepal adaptation stress tester"
        title="Dashboard"
        description="Screen adaptation proposals for ecological, hydrological and social consequences before committing resources. Every number here is generated from this workspace's database."
        actions={
          <>
            <Link to="/graph">
              <Button variant="secondary" icon={<Icon name="graph" />}>
                Explore graph
              </Button>
            </Link>
            <Link to="/assessments/new">
              <Button variant="primary" icon={<Icon name="plus" />}>
                New assessment
              </Button>
            </Link>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:grid-cols-5">
        {data.metrics.map((metric) => (
          <MetricTile key={metric.key} metric={metric} />
        ))}
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
        <section className="panel !p-4">
          <SectionHeading
            title="Assessment sites across Nepal"
            hint={`${sites.length} mapped locations · click a site to open its screening`}
            action={<Badge tone="neutral">Real coordinates</Badge>}
          />
          <NepalMap
            sites={sites}
            height={318}
            alwaysLabels
            onSelect={(site) => {
              if (site.analysisId) navigate(`/assessments/${site.analysisId}?tab=risk`);
            }}
          />
          <div className="mt-3 grid gap-1.5 sm:grid-cols-2">
            {data.nepal_sites.slice(0, 6).map((site) => {
              const risk = site.analysis_id ? riskByAnalysis.get(site.analysis_id) : undefined;
              return (
                <button
                  key={site.id}
                  type="button"
                  disabled={!site.analysis_id}
                  onClick={() =>
                    site.analysis_id
                      ? navigate(`/assessments/${site.analysis_id}?tab=risk`)
                      : undefined
                  }
                  className={`flex items-center justify-between gap-2 rounded-md border border-[var(--border)] px-2.5 py-1.5 text-left text-[11px] transition ${
                    site.analysis_id
                      ? "hover:border-[var(--border-strong)] hover:bg-[var(--surface-2)]"
                      : "opacity-80"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-1.5">
                    <Icon name="pin" size={12} className="shrink-0 text-[var(--text-3)]" />
                    <span className="truncate font-medium">{site.name}</span>
                  </span>
                  {risk ? (
                    <Badge tone={riskTone(risk.level)}>{titleCase(risk.level)}</Badge>
                  ) : (
                    <span className="text-[10px] text-[var(--text-3)]">{site.theme}</span>
                  )}
                </button>
              );
            })}
          </div>
        </section>

        <section className="panel !p-4">
          <SectionHeading
            title="Risk screening"
            hint="Latest assessments ranked by composite screening signal"
            action={
              pathwayMetric ? (
                <span className="num text-[11px] text-[var(--text-3)]">
                  {formatNumber(pathwayMetric.value)} pathways
                </span>
              ) : null
            }
          />
          {data.assessment_risks.length === 0 ? (
            <EmptyState
              title="No risk summaries yet"
              description="Create an assessment and run pathway discovery to generate a risk screening."
              action={
                <Link to="/assessments/new">
                  <Button variant="primary" size="sm">
                    New assessment
                  </Button>
                </Link>
              }
            />
          ) : (
            <div className="space-y-1">
              {data.assessment_risks.map((risk) => (
                <Link
                  key={risk.analysis_id}
                  to={`/assessments/${risk.analysis_id}?tab=risk`}
                  className="block rounded-md border border-transparent px-2 py-2 transition hover:border-[var(--border)] hover:bg-[var(--surface-2)]"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="truncate text-[12.5px] font-medium leading-snug">
                        {risk.title}
                      </div>
                      <div className="mt-0.5 truncate text-[10.5px] text-[var(--text-3)]">
                        {risk.location}
                        {risk.top_outcome ? ` · ${risk.top_outcome}` : ""}
                      </div>
                    </div>
                    <Badge tone={riskTone(risk.level)}>{titleCase(risk.level)}</Badge>
                  </div>
                  <div className="mt-1.5 flex items-center justify-between gap-3">
                    <ScoreBar score={risk.score} />
                    <span className="num text-[10px] text-[var(--text-3)]">
                      {risk.supported_count}/{risk.pathway_count} supported
                    </span>
                  </div>
                </Link>
              ))}
            </div>
          )}
          <div className="mt-3 border-t border-[var(--border)] pt-2.5 text-[10.5px] leading-relaxed text-[var(--text-3)]">
            Risk level combines the strongest adverse pathway with evidence coverage. It is a
            screening index, not a probability of harm.
          </div>
        </section>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
        <section className="panel !p-0">
          <div className="flex items-baseline justify-between px-4 pt-4">
            <SectionHeading title="Recent assessments" hint="Newest proposals in this workspace" />
            <Link to="/assessments" className="link text-[11.5px]">
              View all
            </Link>
          </div>
          {data.recent_analyses.length === 0 ? (
            <div className="px-4 pb-4">
              <EmptyState
                title="No assessments yet"
                description="Describe an adaptation intervention to begin."
                action={
                  <Link to="/assessments/new">
                    <Button variant="primary" size="sm">
                      Create the first assessment
                    </Button>
                  </Link>
                }
              />
            </div>
          ) : (
            <div className="mt-2 overflow-x-auto">
              <table className="table-base">
                <thead>
                  <tr>
                    <th>Assessment</th>
                    <th>Type</th>
                    <th>Pathways</th>
                    <th>Status</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {data.recent_analyses.map((analysis) => (
                    <tr key={analysis.id}>
                      <td>
                        <Link to={`/assessments/${analysis.id}`} className="block max-w-[320px]">
                          <span className="block truncate font-medium">{analysis.title}</span>
                          <span className="block truncate text-[11px] text-[var(--text-3)]">
                            {analysis.location}
                          </span>
                        </Link>
                      </td>
                      <td className="text-[11.5px] text-[var(--text-2)]">
                        {categoryLabel(analysis.intervention_type)}
                      </td>
                      <td className="num text-[11.5px]">
                        {analysis.pathway_count}
                        <span className="text-[var(--text-3)]"> / {analysis.supported_count}</span>
                      </td>
                      <td>
                        <Badge tone={statusTone(analysis.status)}>{statusLabel(analysis.status)}</Badge>
                      </td>
                      <td className="text-[11px] text-[var(--text-3)]">
                        {relativeTime(analysis.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <div className="space-y-4">
          <section className="panel">
            <SectionHeading title="Recent scenarios" hint="Seeded Monte Carlo runs" />
            {data.recent_simulations.length === 0 ? (
              <p className="text-xs text-[var(--text-3)]">No scenario runs recorded yet.</p>
            ) : (
              <div className="space-y-1.5">
                {data.recent_simulations.slice(0, 4).map((simulation) => (
                  <Link
                    key={simulation.id}
                    to={`/scenario-lab?assessment=${simulation.analysis_id}`}
                    className="block rounded-md px-2 py-1.5 transition hover:bg-[var(--surface-2)]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[11.5px] font-medium">{simulation.analysis_title}</span>
                      <span className="num shrink-0 text-[10px] text-[var(--text-3)]">
                        {simulation.iterations} draws
                      </span>
                    </div>
                    <div className="mt-0.5 flex items-center justify-between gap-2 text-[10.5px] text-[var(--text-3)]">
                      <span className="truncate">{simulation.scenario_label}</span>
                      <span className="shrink-0">{relativeTime(simulation.created_at)}</span>
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </section>

          <section className="panel">
            <SectionHeading title="Workspace activity" hint="Persisted audit trail" />
            {data.activity.length === 0 ? (
              <p className="text-xs text-[var(--text-3)]">No recorded activity.</p>
            ) : (
              <ol className="space-y-2">
                {data.activity.slice(0, 5).map((item) => (
                  <li key={item.id} className="flex gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--border-strong)]" />
                    <div className="min-w-0">
                      <div className="truncate text-[11.5px] font-medium">{item.title}</div>
                      <div className="text-[10.5px] text-[var(--text-3)]">
                        {relativeTime(item.created_at)}
                        {item.detail ? ` · ${item.detail}` : ""}
                      </div>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>
      </div>

      <div className="mt-4">
        <InfoNote tone="amber">
          <strong className="font-semibold">Demo workspace.</strong> {data.data_notice}
        </InfoNote>
      </div>
    </div>
  );
}
