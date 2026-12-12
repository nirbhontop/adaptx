import { useMemo, useState } from "react";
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
import { api } from "../../lib/api";
import {
  classificationLabel,
  classificationTone,
  formatDate,
  statusLabel,
  titleCase,
} from "../../lib/format";
import type { PathwayOut, PathwayReviewUpdate } from "../../lib/types";

const REVIEW_OPTIONS: { value: PathwayReviewUpdate["review_status"]; label: string }[] = [
  { value: "unreviewed", label: "Unreviewed" },
  { value: "under_review", label: "Under review" },
  { value: "expert_validated", label: "Expert validated" },
  { value: "rejected", label: "Rejected" },
];

const FACTORS: { key: string; label: string }[] = [
  { key: "evidence_quality", label: "Evidence quality" },
  { key: "relationship_confidence", label: "Link confidence" },
  { key: "mechanistic_plausibility", label: "Mechanistic plausibility" },
  { key: "spatial_compatibility", label: "Spatial compatibility" },
  { key: "temporal_compatibility", label: "Temporal compatibility" },
];

const GEO_LABELS: Record<string, string> = {
  nepal: "Nepal",
  south_asia_hkh: "South Asia / HKH",
  global: "Global",
  other_region: "Other region",
  unstated: "Unstated",
};

const MAPPING_TONES: Record<string, "green" | "blue" | "amber" | "red" | "neutral"> = {
  direct_source: "green",
  established_mechanism: "blue",
  inferred_requires_verification: "amber",
  hypothesis_requires_research: "red",
};

function NodeChip({ node }: { node: PathwayOut["node_sequence"][number] }) {
  return (
    <span
      className={`inline-flex max-w-[220px] items-center gap-1 rounded border px-1.5 py-0.5 text-[10.5px] ${
        node.is_adverse
          ? "border-[color-mix(in_srgb,var(--danger)_28%,transparent)] bg-[var(--danger-soft)] text-[var(--danger)]"
          : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--text-2)]"
      }`}
      title={node.label}
    >
      <span
        className="h-1.5 w-1.5 shrink-0 rounded-full"
        style={{ background: `var(--node-${node.node_type})` }}
      />
      <span className="truncate">{node.label}</span>
    </span>
  );
}

function PathwayCard({
  pathway,
  onReviewed,
}: {
  pathway: PathwayOut;
  onReviewed: (updated: PathwayOut) => void;
}) {
  const [status, setStatus] = useState<PathwayReviewUpdate["review_status"]>(
    (pathway.review_status as PathwayReviewUpdate["review_status"]) ?? "unreviewed",
  );
  const [note, setNote] = useState(pathway.reviewer_note ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const inferredEdges = pathway.edges.filter((edge) => edge.is_inferred);
  const hasHardConstraints = Boolean(
    (pathway.explanation as { hard_constraints?: unknown[] })?.hard_constraints?.length,
  );
  const geo = pathway.geo_summary as {
    label?: string;
    class_counts?: Record<string, number>;
    local_evidence_share?: number;
    foreign_evidence_share?: number;
    mean_transfer_weight?: number;
    method?: string;
  };
  const geoCounts = Object.entries(geo.class_counts ?? {}).filter(([, count]) => count > 0);
  const foreignDominated = geo.label === "Foreign evidence dominated";

  async function save() {
    setSaving(true);
    setError(null);
    setSaved(false);
    try {
      const updated = await api.reviewPathway(pathway.id, {
        review_status: status,
        reviewer_note: note,
      });
      onReviewed(updated);
      setSaved(true);
      window.setTimeout(() => setSaved(false), 2000);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save review.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <article className="card overflow-hidden">
      <div className="border-b border-[var(--border)] px-4 py-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <h3 className="text-[13px] font-semibold leading-snug">{pathway.name}</h3>
            <div className="mt-1 flex flex-wrap items-center gap-1.5">
              <Badge tone={classificationTone(pathway.classification)}>
                {classificationLabel(pathway.classification)}
              </Badge>
              <Badge tone={pathway.review_status === "expert_validated" ? "green" : "neutral"}>
                {statusLabel(pathway.review_status)}
              </Badge>
              {inferredEdges.length ? (
                <Badge tone="amber">
                  {inferredEdges.length} inferred link{inferredEdges.length === 1 ? "" : "s"}
                </Badge>
              ) : null}
              {pathway.explanation.entry_mapping ? (
                <Badge
                  tone={
                    MAPPING_TONES[pathway.explanation.entry_mapping.mapping_class] ?? "neutral"
                  }
                  className="max-w-full truncate"
                >
                  via {pathway.explanation.entry_mapping.mechanism_label}
                </Badge>
              ) : null}
              {geo.label ? (
                <Badge
                  tone={
                    geo.label === "Nepal-anchored"
                      ? "green"
                      : foreignDominated
                        ? "amber"
                        : "neutral"
                  }
                >
                  {geo.label}
                </Badge>
              ) : null}
              <span className="text-[10px] text-[var(--text-3)]">
                {pathway.hops} hops · {formatDate(pathway.created_at)}
              </span>
            </div>
          </div>
          <div className="shrink-0 text-right">
            <div className="num text-lg font-semibold leading-none">{pathway.score.toFixed(1)}</div>
            <div className="text-[9px] uppercase tracking-[0.09em] text-[var(--text-3)]">
              rank index
            </div>
          </div>
        </div>

        <div className="mt-2.5 flex flex-wrap items-center gap-1">
          {pathway.node_sequence.map((node, index) => (
            <span key={`${pathway.id}-${node.id}-${index}`} className="flex items-center gap-1">
              {index > 0 ? <Icon name="chevronRight" size={10} className="text-[var(--text-3)]" /> : null}
              <NodeChip node={node} />
            </span>
          ))}
        </div>
      </div>

      <details className="group">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-2 text-[11px] font-medium text-[var(--text-2)] hover:bg-[var(--surface-2)]">
          <span className="flex items-center gap-1.5">
            <Icon name="layers" size={13} />
            Evidence, scoring and review
          </span>
          <Icon name="chevronDown" size={13} className="transition group-open:rotate-180" />
        </summary>

        <div className="grid gap-4 border-t border-[var(--border)] px-4 py-3 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
          <div>
            <SectionHeading title="Link-by-link evidence" hint={`${pathway.edges.length} relationships in this chain`} />
            <ol className="space-y-2">
              {pathway.edges.map((edge, index) => (
                <li
                  key={edge.id}
                  className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2"
                >
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="num text-[9px] text-[var(--text-3)]">{index + 1}</span>
                    <span className="font-medium">{edge.source}</span>
                    <Icon name="arrowRight" size={10} className="text-[var(--text-3)]" />
                    <span className="font-medium">{edge.target}</span>
                    <Badge tone={edge.polarity < 0 ? "red" : "green"}>{edge.relation_type}</Badge>
                    {edge.is_inferred ? <Badge tone="amber">inferred</Badge> : null}
                    <span className="text-[9px] text-[var(--text-3)]" title={edge.geo_scope}>
                      {GEO_LABELS[edge.geo_class] ?? "Unstated"} · applicability{" "}
                      {(edge.transferability_weight * 100).toFixed(0)}%
                    </span>
                  </div>
                  <p className="mt-1 text-[10.5px] leading-relaxed text-[var(--text-2)]">
                    {edge.excerpt || "No verbatim excerpt attached."}
                  </p>
                  <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[9.5px] text-[var(--text-3)]">
                    <span>{titleCase(edge.evidence_class)}</span>
                    <span>{titleCase(edge.evidence_strength)} evidence</span>
                    <span className="num">confidence {(edge.confidence * 100).toFixed(0)}%</span>
                    {edge.document_title ? (
                      edge.doi ? (
                        <a
                          className="link"
                          href={`https://doi.org/${edge.doi}`}
                          target="_blank"
                          rel="noreferrer"
                        >
                          {edge.document_title.slice(0, 60)}
                          {edge.document_title.length > 60 ? "…" : ""}
                        </a>
                      ) : (
                        <span>{edge.document_title}</span>
                      )
                    ) : (
                      <span>no citation</span>
                    )}
                  </div>
                  {edge.conditions.length ? (
                    <div className="mt-1 flex flex-wrap gap-1">
                      {edge.conditions.map((condition) => (
                        <span
                          key={condition}
                          className="rounded bg-[var(--surface-3)] px-1.5 py-0.5 text-[9px] text-[var(--text-3)]"
                        >
                          {condition}
                        </span>
                      ))}
                    </div>
                  ) : null}
                  {edge.contradicting_evidence.length ? (
                    <div className="mt-1 text-[9.5px] text-[var(--danger)]">
                      {edge.contradicting_evidence.length} contradicting record(s) attached.
                    </div>
                  ) : null}
                </li>
              ))}
            </ol>
          </div>

          <div className="space-y-4">
            <div>
              <SectionHeading
                title="Score decomposition"
                hint="Composite = 100 × factor product; not a probability"
              />
              <ScoreBar score={pathway.score} />
              <div className="mt-2.5 space-y-2">
                {FACTORS.map((factor) => {
                  const value = pathway.factor_scores[factor.key];
                  if (value === undefined) return null;
                  return (
                    <div key={factor.key}>
                      <div className="mb-1 flex justify-between text-[10px] text-[var(--text-3)]">
                        <span>{factor.label}</span>
                        <span className="num">{(value * 100).toFixed(0)}%</span>
                      </div>
                      <ProgressBar
                        value={value * 100}
                        tone={value >= 0.7 ? "green" : value >= 0.45 ? "amber" : "red"}
                        label={`${factor.label} ${(value * 100).toFixed(0)} percent`}
                      />
                    </div>
                  );
                })}
              </div>
              {hasHardConstraints ? (
                <p className="mt-2 text-[10px] leading-relaxed text-[var(--warning)]">
                  Hard design constraints are recorded on this pathway. Review them before relying
                  on the chain.
                </p>
              ) : null}
            </div>

            {geoCounts.length ? (
              <div className="rounded-md border border-[var(--border)] p-2.5">
                <SectionHeading
                  title="Geographic transferability"
                  hint={geo.label ?? "Evidence geography"}
                />
                <div className="flex flex-wrap gap-1">
                  {geoCounts.map(([key, count]) => (
                    <span
                      key={key}
                      className="rounded bg-[var(--surface-3)] px-1.5 py-0.5 text-[9.5px] text-[var(--text-2)]"
                    >
                      {GEO_LABELS[key] ?? key}: <span className="num">{count}</span>
                    </span>
                  ))}
                </div>
                <div className="mt-2 grid grid-cols-2 gap-1.5 text-[10px] text-[var(--text-3)]">
                  <span>
                    Local evidence share:{" "}
                    <span className="num text-[var(--text-2)]">
                      {((geo.local_evidence_share ?? 0) * 100).toFixed(0)}%
                    </span>
                  </span>
                  <span>
                    Mean transfer weight:{" "}
                    <span className="num text-[var(--text-2)]">
                      {((geo.mean_transfer_weight ?? 0) * 100).toFixed(0)}%
                    </span>
                  </span>
                </div>
                {foreignDominated ? (
                  <p className="mt-1.5 text-[9.5px] leading-relaxed text-[var(--warning)]">
                    Most links were observed outside Nepal. Treat local applicability as an open
                    question, not an assumption.
                  </p>
                ) : null}
                {geo.method ? (
                  <p className="mt-1.5 text-[9px] leading-relaxed text-[var(--text-3)]">
                    {geo.method}
                  </p>
                ) : null}
              </div>
            ) : null}

            <div>
              <SectionHeading title="Analyst review" hint="Saved to the assessment audit trail" />
              <label className="field-label" htmlFor={`status-${pathway.id}`}>
                Review status
              </label>
              <select
                id={`status-${pathway.id}`}
                className="select"
                value={status}
                onChange={(event) =>
                  setStatus(event.target.value as PathwayReviewUpdate["review_status"])
                }
              >
                {REVIEW_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
              <label className="field-label mt-2" htmlFor={`note-${pathway.id}`}>
                Reviewer note
              </label>
              <textarea
                id={`note-${pathway.id}`}
                className="textarea min-h-[70px]"
                placeholder="Local measurements needed, weak bridge, contradicting study..."
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
              {error ? <p className="field-error">{error}</p> : null}
              <div className="mt-2 flex items-center gap-2">
                <Button size="sm" variant="primary" onClick={save} loading={saving}>
                  Save review
                </Button>
                {saved ? (
                  <span className="flex items-center gap-1 text-[10.5px] text-[var(--positive)]">
                    <Icon name="check" size={12} /> Saved
                  </span>
                ) : null}
              </div>
            </div>
          </div>
        </div>
      </details>
    </article>
  );
}

export function PathwaysTab({
  pathways,
  onReviewed,
  onRun,
  running,
}: {
  pathways: PathwayOut[];
  onReviewed: (pathway: PathwayOut) => void;
  onRun: () => void;
  running: boolean;
}) {
  const [search, setSearch] = useState("");
  const [classification, setClassification] = useState("all");

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return pathways.filter((pathway) => {
      if (classification !== "all" && pathway.classification !== classification) return false;
      if (!term) return true;
      return (
        pathway.name.toLowerCase().includes(term) ||
        pathway.node_sequence.some((node) => node.label.toLowerCase().includes(term))
      );
    });
  }, [pathways, search, classification]);

  return (
    <div>
      <div className="mb-3 flex flex-col gap-2 sm:flex-row">
        <div className="relative flex-1">
          <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-3)]">
            <Icon name="search" size={14} />
          </span>
          <input
            className="input !pl-8"
            placeholder="Search pathways or nodes"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="Search pathways"
          />
        </div>
        <select
          className="select sm:w-[220px]"
          value={classification}
          onChange={(event) => setClassification(event.target.value)}
          aria-label="Filter by classification"
        >
          <option value="all">All classifications</option>
          <option value="directly_supported">Directly supported</option>
          <option value="indirectly_supported">Indirectly supported</option>
          <option value="partially_supported">Partially supported</option>
          <option value="hypothesis_requiring_verification">Requires verification</option>
          <option value="contradicted_by_evidence">Contradicted</option>
          <option value="insufficient_evidence">Insufficient evidence</option>
        </select>
      </div>

      <div className="mb-3">
        <InfoNote tone="neutral">
          Scores rank candidate chains; they are not probabilities. Expand a pathway to inspect each
          link, its citation, inferred bridges and factor decomposition. {filtered.length} of{" "}
          {pathways.length} pathways shown.
        </InfoNote>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          icon="graph"
          title={pathways.length === 0 ? "No pathways generated yet" : "No pathways match this filter"}
          description={
            pathways.length === 0
              ? "Run pathway discovery to scan the curated evidence graph for adverse consequence chains."
              : "Clear the filter or search term to see all candidate chains."
          }
          action={
            pathways.length === 0 ? (
              <Button variant="primary" size="sm" onClick={onRun} loading={running} icon={<Icon name="refresh" />}>
                Run pathway discovery
              </Button>
            ) : (
              <Button
                size="sm"
                onClick={() => {
                  setSearch("");
                  setClassification("all");
                }}
              >
                Clear filters
              </Button>
            )
          }
        />
      ) : (
        <div className="space-y-2.5">
          {filtered.map((pathway) => (
            <PathwayCard key={pathway.id} pathway={pathway} onReviewed={onReviewed} />
          ))}
        </div>
      )}
    </div>
  );
}
