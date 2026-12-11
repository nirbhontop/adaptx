import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { titleCase } from "../lib/format";
import type { GraphGap, GraphNodeDetail, GraphResponse } from "../lib/types";
import { InferredBadge, Tag } from "../components/Badges";
import GraphCanvas from "../components/GraphCanvas";
import { EmptyState, ErrorBanner, Loading, PageHeader, Panel } from "../components/Panels";

const NODE_TYPES = [
  "intervention",
  "mechanism",
  "variable",
  "outcome",
  "ecosystem",
  "population",
  "sector",
  "location",
];

const EVIDENCE_CLASSES = [
  "causal_synthesis",
  "causal_observational",
  "causal_modeling",
  "mechanism_supported",
  "review",
  "association",
  "mechanism_inference",
  "definitional_bridge",
  "contextual",
];

export default function Graph() {
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [selected, setSelected] = useState<GraphNodeDetail | null>(null);
  const [gaps, setGaps] = useState<GraphGap[]>([]);
  const [nodeType, setNodeType] = useState("");
  const [evidenceClass, setEvidenceClass] = useState("");
  const [includeInferred, setIncludeInferred] = useState(true);
  const [minConfidence, setMinConfidence] = useState(0);
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .graph({
        nodeType: nodeType || undefined,
        evidenceClass: evidenceClass || undefined,
        includeInferred,
        minConfidence,
        search: search || undefined,
      })
      .then((response) => {
        setGraph(response);
        setSelected(null);
      })
      .catch((err: Error) => setError(err.message));
  }, [nodeType, evidenceClass, includeInferred, minConfidence, search]);

  useEffect(() => {
    api
      .graphGaps()
      .then((response) => setGaps(response.gaps))
      .catch(() => undefined);
  }, []);

  async function selectNode(nodeId: string) {
    try {
      setSelected(await api.graphNode(nodeId));
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Evidence graph"
        title="Traverse what is documented — and what is only inferred."
        description="Nodes are interventions, mechanisms, variables, ecosystems and adverse outcomes. Solid edges cite a source record; dashed violet edges are explicit mechanistic bridges awaiting verification."
      />

      <ErrorBanner message={error} />

      <div className="mb-4 flex flex-wrap items-end gap-3 rounded-xl border border-ink-700/60 bg-ink-900/50 px-4 py-3">
        <div>
          <label className="label">Node type</label>
          <select value={nodeType} onChange={(event) => setNodeType(event.target.value)} className="input !w-40 !py-1.5 text-xs">
            <option value="">All types</option>
            {NODE_TYPES.map((type) => (
              <option key={type} value={type}>
                {titleCase(type)}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="label">Evidence class</label>
          <select
            value={evidenceClass}
            onChange={(event) => setEvidenceClass(event.target.value)}
            className="input !w-48 !py-1.5 text-xs"
          >
            <option value="">All classes</option>
            {EVIDENCE_CLASSES.map((item) => (
              <option key={item} value={item}>
                {titleCase(item)}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="label">Min confidence: {minConfidence.toFixed(2)}</label>
          <input
            type="range"
            min={0}
            max={0.95}
            step={0.05}
            value={minConfidence}
            onChange={(event) => setMinConfidence(Number(event.target.value))}
            className="w-32 accent-[#5fa887]"
          />
        </div>
        <div>
          <label className="label">Node search</label>
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="e.g. sediment"
            className="input !w-40 !py-1.5 text-xs"
          />
        </div>
        <label className="mb-1 flex items-center gap-2 text-[11px] text-slate-400">
          <input
            type="checkbox"
            checked={includeInferred}
            onChange={(event) => setIncludeInferred(event.target.checked)}
            className="accent-[#5fa887]"
          />
          Include inferred edges
        </label>
        <div className="ml-auto mb-1 font-mono text-[10px] text-slate-600">
          {graph ? `${graph.node_count} nodes · ${graph.edge_count} edges` : "loading…"}
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          {!graph ? (
            <Panel>
              <Loading label="Laying out the evidence graph" />
            </Panel>
          ) : (
            <GraphCanvas
              nodes={graph.nodes}
              edges={graph.edges}
              selectedId={selected?.node.id ?? null}
              onSelect={selectNode}
            />
          )}
          <p className="mt-2 px-1 text-[10px] leading-relaxed text-slate-600">
            {graph?.notice}
          </p>
        </div>

        <div>
          {selected ? (
            <NodePanel detail={selected} />
          ) : (
            <Panel>
              <EmptyState
                title="Select a node"
                detail="Click any node to inspect its description, incoming and outgoing relationships with full citations."
              />
            </Panel>
          )}
        </div>
      </div>

      <div className="mt-5">
        <Panel
          title="Co-occurrence gaps"
          subtitle="Pairs mentioned in the same indexed passage with no explicit relationship"
        >
          {gaps.length === 0 ? (
            <EmptyState
              title="No gaps above the threshold"
              detail="Gaps require at least one shared passage after excluding already-connected pairs."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-ink-800">
                    <th className="table-head px-5 py-2">Pair</th>
                    <th className="table-head px-3 py-2 text-right">Shared passages</th>
                    <th className="table-head px-5 py-2">Suggested check</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-800/60">
                  {gaps.map((gap) => (
                    <tr key={`${gap.source_node_id}-${gap.target_node_id}`} className="hover:bg-ink-850/40">
                      <td className="px-5 py-2.5 text-slate-300">
                        {gap.source_label} <span className="text-slate-600">↔</span> {gap.target_label}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono text-slate-400">
                        {gap.cooccurrence_count}
                      </td>
                      <td className="px-5 py-2.5 text-[10px] text-slate-500">{gap.suggested_check}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}

function NodePanel({ detail }: { detail: GraphNodeDetail }) {
  const { node } = detail;
  return (
    <div className="space-y-3">
      <Panel>
        <div className="p-4">
          <div className="flex flex-wrap gap-1.5">
            <Tag tone="moss">{titleCase(node.node_type)}</Tag>
            <Tag>{node.geo_scope}</Tag>
            {node.is_adverse ? <Tag tone="red">adverse outcome</Tag> : null}
            <Tag>{node.relationship_count} links</Tag>
          </div>
          <h2 className="mt-2 font-display text-lg leading-snug text-slate-100">{node.label}</h2>
          <p className="mt-1.5 text-[11px] leading-relaxed text-slate-400">{node.description}</p>
          {node.aliases.length > 0 ? (
            <div className="mt-2 font-mono text-[9px] text-slate-600">aliases: {node.aliases.join(", ")}</div>
          ) : null}
        </div>
      </Panel>

      <Panel title={`Outgoing (${detail.outgoing.length})`}>
        <RelationshipList relationships={detail.outgoing} direction="out" />
      </Panel>
      <Panel title={`Incoming (${detail.incoming.length})`}>
        <RelationshipList relationships={detail.incoming} direction="in" />
      </Panel>
    </div>
  );
}

function RelationshipList({
  relationships,
  direction,
}: {
  relationships: GraphNodeDetail["incoming"];
  direction: "in" | "out";
}) {
  if (relationships.length === 0) {
    return <p className="px-4 py-5 text-center text-[10px] text-slate-600">None.</p>;
  }
  return (
    <div className="max-h-72 divide-y divide-ink-800/60 overflow-y-auto">
      {relationships.map((relationship) => (
        <div key={relationship.id} className="px-4 py-2.5">
          <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-slate-300">
            <span className="text-slate-600">{direction === "out" ? "→" : "←"}</span>
            {direction === "out" ? relationship.target_label : relationship.source_label}
            <Tag>{relationship.relation_type}</Tag>
            {relationship.is_inferred ? <InferredBadge /> : null}
          </div>
          <p className="mt-1 line-clamp-2 text-[10px] leading-relaxed text-slate-500">
            {relationship.excerpt || relationship.description}
          </p>
          <div className="mt-1 font-mono text-[9px] text-slate-600">
            {relationship.document_title ?? "no direct citation"}
            {relationship.doi ? ` · ${relationship.doi}` : ""}
          </div>
        </div>
      ))}
    </div>
  );
}
