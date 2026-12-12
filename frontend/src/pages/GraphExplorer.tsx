import { useMemo, useState } from "react";
import { Icon } from "../components/Icons";
import GraphCanvas from "../components/GraphCanvas";
import {
  Badge,
  Button,
  ErrorState,
  InfoNote,
  LoadingState,
  PageHeader,
  Panel,
  SectionHeading,
  StatTile,
} from "../components/ui";
import { api } from "../lib/api";
import { useApi, useDebounced, useDocumentTitle } from "../lib/hooks";
import { formatNumber, titleCase } from "../lib/format";
import type { RelationshipOut } from "../lib/types";

const NODE_TYPES = [
  "intervention",
  "mechanism",
  "variable",
  "ecosystem",
  "outcome",
  "population",
  "sector",
  "location",
];

const EVIDENCE_CLASSES = [
  "empirical",
  "review",
  "model",
  "theoretical",
  "expert_opinion",
  "inferred",
];

const CONFIDENCE_OPTIONS = [
  { value: 0, label: "Any confidence" },
  { value: 0.4, label: "≥ 40%" },
  { value: 0.6, label: "≥ 60%" },
  { value: 0.75, label: "≥ 75%" },
];

function RelationshipRow({ relationship }: { relationship: RelationshipOut }) {
  return (
    <li className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2">
      <div className="flex flex-wrap items-center gap-1 text-[10.5px]">
        <span className="font-medium">{relationship.source_label}</span>
        <Icon name="arrowRight" size={9} className="text-[var(--text-3)]" />
        <span className="font-medium">{relationship.target_label}</span>
      </div>
      <p className="mt-1 line-clamp-3 text-[10px] leading-relaxed text-[var(--text-2)]">
        {relationship.excerpt || relationship.description}
      </p>
      <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[9px] text-[var(--text-3)]">
        <span>{titleCase(relationship.evidence_class)}</span>
        <span className="num">confidence {(relationship.confidence * 100).toFixed(0)}%</span>
        <span>{titleCase(relationship.evidence_strength)}</span>
        {relationship.is_inferred ? <span className="text-[var(--warning)]">inferred</span> : null}
        {relationship.document_title ? (
          relationship.doi ? (
            <a
              href={`https://doi.org/${relationship.doi}`}
              target="_blank"
              rel="noreferrer"
              className="link max-w-[220px] truncate"
            >
              {relationship.document_title}
            </a>
          ) : (
            <span className="max-w-[220px] truncate">{relationship.document_title}</span>
          )
        ) : (
          <span>no citation</span>
        )}
      </div>
    </li>
  );
}

export default function GraphExplorer() {
  useDocumentTitle("Causal graph explorer");
  const [search, setSearch] = useState("");
  const [nodeType, setNodeType] = useState("all");
  const [evidenceClass, setEvidenceClass] = useState("all");
  const [includeInferred, setIncludeInferred] = useState(true);
  const [minConfidence, setMinConfidence] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const debouncedSearch = useDebounced(search, 300);

  const { data, loading, error, reload } = useApi(
    () =>
      api.graph({
        node_type: nodeType === "all" ? undefined : nodeType,
        evidence_class: evidenceClass === "all" ? undefined : evidenceClass,
        include_inferred: includeInferred,
        min_confidence: minConfidence || undefined,
        search: debouncedSearch.trim() || undefined,
      }),
    [nodeType, evidenceClass, includeInferred, minConfidence, debouncedSearch],
  );

  const gaps = useApi(() => api.graphGaps(10), []);
  const detail = useApi(
    () => (selectedId ? api.graphNode(selectedId) : Promise.resolve(null)),
    [selectedId],
  );

  const selectedNode = useMemo(
    () => data?.nodes.find((node) => node.id === selectedId) ?? null,
    [data, selectedId],
  );

  const inferredCount = data?.edges.filter((edge) => edge.is_inferred).length ?? 0;

  return (
    <div>
      <PageHeader
        eyebrow="Evidence graph"
        title="Causal graph explorer"
        description="Inspect the documented and explicitly inferred causal links that pathway discovery traverses. Filters apply on the server; selecting a node loads its cited relationships."
        actions={
          <Button variant="secondary" onClick={reload} icon={<Icon name="refresh" />}>
            Refresh graph
          </Button>
        }
      />

      <section className="panel !p-3.5">
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-[minmax(0,1.5fr)_repeat(4,minmax(0,1fr))]">
          <div className="relative">
            <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-3)]">
              <Icon name="search" size={14} />
            </span>
            <input
              className="input !pl-8"
              placeholder="Search node labels and descriptions"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              aria-label="Search graph nodes"
            />
          </div>
          <select
            className="select"
            value={nodeType}
            onChange={(event) => setNodeType(event.target.value)}
            aria-label="Filter by node type"
          >
            <option value="all">All node types</option>
            {NODE_TYPES.map((type) => (
              <option key={type} value={type}>
                {titleCase(type)}
              </option>
            ))}
          </select>
          <select
            className="select"
            value={evidenceClass}
            onChange={(event) => setEvidenceClass(event.target.value)}
            aria-label="Filter by evidence class"
          >
            <option value="all">All evidence classes</option>
            {EVIDENCE_CLASSES.map((value) => (
              <option key={value} value={value}>
                {titleCase(value)}
              </option>
            ))}
          </select>
          <select
            className="select"
            value={minConfidence}
            onChange={(event) => setMinConfidence(Number(event.target.value))}
            aria-label="Minimum edge confidence"
          >
            {CONFIDENCE_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <label className="flex cursor-pointer items-center gap-2 rounded-md border border-[var(--border)] px-2.5 py-2 text-[11px] text-[var(--text-2)]">
            <input
              type="checkbox"
              className="h-3.5 w-3.5 accent-[var(--primary)]"
              checked={includeInferred}
              onChange={(event) => setIncludeInferred(event.target.checked)}
            />
            Include inferred bridges
          </label>
        </div>
      </section>

      <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <StatTile label="Nodes shown" value={data ? formatNumber(data.node_count) : "—"} />
        <StatTile label="Edges shown" value={data ? formatNumber(data.edge_count) : "—"} />
        <StatTile label="Inferred edges" value={inferredCount} hint="Dashed bridges in the canvas" />
        <StatTile
          label="Selected node"
          value={selectedNode ? titleCase(selectedNode.node_type) : "None"}
          hint={selectedNode?.label ?? "Click any node to inspect it"}
        />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
        <section>
          {loading ? (
            <LoadingState label="Loading graph" rows={6} />
          ) : error || !data ? (
            <ErrorState message={error ?? "Graph data is unavailable."} onRetry={reload} />
          ) : data.nodes.length === 0 ? (
            <div className="card px-6 py-16 text-center">
              <p className="text-sm font-semibold">No nodes match these filters</p>
              <p className="mt-1 text-xs text-[var(--text-3)]">
                Clear the search or widen the evidence class and confidence filters.
              </p>
              <Button
                className="mt-3"
                size="sm"
                onClick={() => {
                  setSearch("");
                  setNodeType("all");
                  setEvidenceClass("all");
                  setMinConfidence(0);
                  setIncludeInferred(true);
                }}
              >
                Clear filters
              </Button>
            </div>
          ) : (
            <>
              <GraphCanvas
                nodes={data.nodes}
                edges={data.edges}
                selectedId={selectedId}
                onSelect={setSelectedId}
                height={560}
              />
              <p className="mt-2 text-[10px] leading-relaxed text-[var(--text-3)]">
                {data.notice}
              </p>
            </>
          )}
        </section>

        <section className="panel xl:sticky xl:top-[70px] xl:max-h-[640px] xl:overflow-y-auto">
          <SectionHeading
            title="Node inspector"
            hint={selectedNode ? titleCase(selectedNode.node_type) : "Nothing selected"}
          />
          {!selectedId ? (
            <p className="text-xs leading-relaxed text-[var(--text-3)]">
              Select a node in the graph to see its definition and the documented relationships that
              enter and leave it.
            </p>
          ) : detail.loading ? (
            <LoadingState label="Loading node" rows={4} />
          ) : detail.error || !detail.data ? (
            <ErrorState
              message={detail.error ?? "Node detail is unavailable."}
              onRetry={detail.reload}
            />
          ) : (
            <div className="space-y-4">
              <div>
                <h3 className="text-sm font-semibold leading-snug">{detail.data.node.label}</h3>
                <p className="mt-1 text-[11px] leading-relaxed text-[var(--text-2)]">
                  {detail.data.node.description || "No description recorded."}
                </p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <Badge tone="neutral">{titleCase(detail.data.node.node_type)}</Badge>
                  <Badge tone="neutral">{detail.data.node.geo_scope}</Badge>
                  {detail.data.node.is_adverse ? <Badge tone="red">Adverse outcome</Badge> : null}
                  <Badge tone="blue">
                    {detail.data.node.relationship_count} link
                    {detail.data.node.relationship_count === 1 ? "" : "s"}
                  </Badge>
                </div>
              </div>

              <div>
                <SectionHeading title={`Incoming (${detail.data.incoming.length})`} />
                {detail.data.incoming.length ? (
                  <ul className="space-y-1.5">
                    {detail.data.incoming.slice(0, 10).map((relationship) => (
                      <RelationshipRow key={relationship.id} relationship={relationship} />
                    ))}
                  </ul>
                ) : (
                  <p className="text-[11px] text-[var(--text-3)]">No incoming relationships.</p>
                )}
              </div>

              <div>
                <SectionHeading title={`Outgoing (${detail.data.outgoing.length})`} />
                {detail.data.outgoing.length ? (
                  <ul className="space-y-1.5">
                    {detail.data.outgoing.slice(0, 10).map((relationship) => (
                      <RelationshipRow key={relationship.id} relationship={relationship} />
                    ))}
                  </ul>
                ) : (
                  <p className="text-[11px] text-[var(--text-3)]">No outgoing relationships.</p>
                )}
              </div>
            </div>
          )}
        </section>
      </div>

      <section className="panel mt-4">
        <SectionHeading
          title="Graph gaps"
          hint="Node pairs that co-occur in pathways without a direct documented edge"
          action={<Badge tone="amber">{gaps.data?.gaps.length ?? 0} candidates</Badge>}
        />
        {gaps.loading ? (
          <LoadingState label="Scanning for gaps" rows={3} />
        ) : gaps.error ? (
          <ErrorState message={gaps.error} onRetry={gaps.reload} />
        ) : !gaps.data?.gaps.length ? (
          <p className="text-xs text-[var(--text-3)]">No gap candidates returned.</p>
        ) : (
          <div className="grid gap-2 lg:grid-cols-2">
            {gaps.data.gaps.map((gap) => (
              <div
                key={`${gap.source_node_id}-${gap.target_node_id}`}
                className="rounded-md border border-[var(--border)] px-3 py-2.5"
              >
                <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-medium">
                  <span>{gap.source_label}</span>
                  <Icon name="arrowRight" size={10} className="text-[var(--text-3)]" />
                  <span>{gap.target_label}</span>
                  <Badge tone="neutral">{gap.cooccurrence_count} co-occurrences</Badge>
                </div>
                <p className="mt-1 text-[10.5px] leading-relaxed text-[var(--text-2)]">
                  {gap.reason}
                </p>
                <p className="mt-1 text-[10px] leading-relaxed text-[var(--text-3)]">
                  Check: {gap.suggested_check}
                </p>
              </div>
            ))}
          </div>
        )}
        <InfoNote tone="neutral">
          Gaps are prompts for literature search and field verification, not claims that a causal
          link is absent.
        </InfoNote>
      </section>
    </div>
  );
}
