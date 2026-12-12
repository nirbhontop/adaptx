import { Badge, SectionHeading } from "../../components/ui";
import type {
  PathwayDiagnostics,
  PathwayDiagnosticsNode,
  PathwayMechanism,
} from "../../lib/types";

const PROVENANCE_TONES: Record<string, "green" | "blue" | "amber" | "red" | "neutral"> = {
  direct_source: "green",
  established_mechanism: "blue",
  inferred_requires_verification: "amber",
  hypothesis_requires_research: "red",
};

function MechanismRow({ mechanism }: { mechanism: PathwayMechanism }) {
  return (
    <details className="rounded-md border border-[var(--border)] bg-[var(--surface-2)]">
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-1.5 px-2.5 py-1.5 text-[11px]">
        <span className="font-medium text-[var(--text-1)]">{mechanism.label}</span>
        <Badge tone={PROVENANCE_TONES[mechanism.provenance_class] ?? "neutral"}>
          {mechanism.provenance_label}
        </Badge>
        <span className="num text-[9.5px] text-[var(--text-3)]">
          confidence {(mechanism.mapping_confidence * 100).toFixed(0)}%
        </span>
        <span className="text-[9.5px] text-[var(--text-3)]">
          {mechanism.matched_nodes.length} matched node(s)
        </span>
      </summary>
      <div className="space-y-1.5 border-t border-[var(--border)] px-2.5 py-2">
        {mechanism.rationale ? (
          <p className="text-[10.5px] leading-relaxed text-[var(--text-2)]">{mechanism.rationale}</p>
        ) : null}

        {mechanism.matched_nodes.map((node) => (
          <div
            key={`${mechanism.id}-${node.node_id}-${node.match_method}`}
            className="rounded border border-[var(--border)] px-2 py-1.5"
          >
            <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
              <span className="font-medium text-[var(--text-1)]">{node.label}</span>
              <Badge tone={PROVENANCE_TONES[node.provenance_class] ?? "neutral"}>
                {node.provenance_label}
              </Badge>
              <span className="text-[var(--text-3)]">
                {node.match_method.replace(/_/g, " ")} · match {(node.match_score * 100).toFixed(0)}% ·
                mapping {(node.mapping_confidence * 100).toFixed(0)}%
              </span>
              <span className="num text-[9px] text-[var(--text-3)]">
                out {node.total_outgoing_edges} / supported {node.supported_outgoing_edges}
                {node.paths_enumerated ? ` / ${node.paths_enumerated} path(s)` : ""}
              </span>
            </div>
            <div className="mt-0.5 text-[9px] text-[var(--text-3)]">
              {node.geo_applicability.node_geo_scope} · applicability{" "}
              {node.geo_applicability.relevance.replace(/_/g, " ")}
            </div>
            {node.entry_excluded_reason ? (
              <p className="mt-0.5 text-[9.5px] text-[var(--text-3)]">
                not used as a traversal entry: {node.entry_excluded_reason}
              </p>
            ) : null}
            {node.rejected_outgoing_edges.length ? (
              <ul className="mt-1 space-y-0.5">
                {node.rejected_outgoing_edges.map((edge) => (
                  <li key={edge.edge_id} className="text-[9.5px] text-[var(--text-3)]">
                    rejected {edge.edge_id} → {edge.target_node_id}: {edge.reason}
                  </li>
                ))}
              </ul>
            ) : null}
            {node.rejected_relationship_details?.length ? (
              <ul className="mt-1 space-y-0.5">
                {(node.rejected_relationship_details ?? []).map((edge) => (
                  <li key={edge.edge_id} className="text-[9.5px] text-[var(--text-3)]">
                    rejected during traversal {edge.edge_id} → {edge.target_node_id}: {edge.reason}
                  </li>
                ))}
              </ul>
            ) : null}
            {node.unresolved_links.length ? (
              <ul className="mt-1 space-y-0.5">
                {node.unresolved_links.map((link, index) => (
                  <li key={index} className="text-[9.5px] text-[var(--text-3)]">
                    unresolved: {link}
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        ))}

        {mechanism.rejected_matches.length ? (
          <div>
            <div className="eyebrow mb-0.5">Rejected candidate nodes</div>
            <ul className="space-y-0.5">
              {mechanism.rejected_matches.map((match) => (
                <li key={match.node_id} className="text-[9.5px] text-[var(--text-3)]">
                  {match.label}: {match.reason}
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {mechanism.missing_evidence.length ? (
          <div>
            <div className="eyebrow mb-0.5">Missing evidence</div>
            <ul className="space-y-0.5">
              {mechanism.missing_evidence.map((item, index) => (
                <li key={index} className="text-[9.5px] leading-relaxed text-[var(--text-3)]">
                  {item}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    </details>
  );
}

function Metric({ label, value, hint }: { label: string; value: number | string; hint?: string }) {
  return (
    <div className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2">
      <div className="eyebrow">{label}</div>
      <div className="num mt-1 text-lg font-semibold">{value}</div>
      {hint ? <p className="mt-0.5 text-[10px] leading-relaxed text-[var(--text-3)]">{hint}</p> : null}
    </div>
  );
}

function NodeChip({ node }: { node: PathwayDiagnosticsNode }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-[var(--border)] px-2 py-0.5 text-[10px] text-[var(--text-2)]">
      {node.label}
      <span className="num text-[9.5px] text-[var(--text-3)]">
        out {node.outgoing_relationships} / in {node.incoming_relationships}
      </span>
    </span>
  );
}

export function PathwayDiagnosticsPanel({
  diagnostics,
}: {
  diagnostics: PathwayDiagnostics | undefined;
}) {
  if (!diagnostics?.traversal || !diagnostics.graph) return null;
  const graph = diagnostics.graph;
  const traversal = diagnostics.traversal;
  const outcome = diagnostics.outcome;
  const classification = diagnostics.classification;
  const why = outcome?.why_no_pathway ?? null;
  const rejectedReasons = Object.entries(traversal.rejection_reasons);
  const terminalReasons = Object.entries(traversal.terminal_stop_reasons);
  const filtered = Object.entries(graph.filtered_relationships).filter(([, count]) => count > 0);
  const related = diagnostics.graph_related_nodes;
  const decomposition = diagnostics.intervention_decomposition;

  return (
    <section className="panel">
      <SectionHeading
        title="Pathway discovery diagnostics"
        hint="Counts come from the last graph traversal. Nothing here is an inferred pathway."
        action={
          <Badge tone={outcome?.pathways_created ? "green" : "amber"}>
            {outcome?.pathways_created ?? 0} pathway(s)
          </Badge>
        }
      />

      <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
        <Metric
          label="Relevant starting nodes"
          value={classification?.relevant_start_nodes_count ?? 0}
          hint={
            classification?.selected_start_node_id
              ? `Selected: ${classification.selected_start_node_id}`
              : "No start node selected"
          }
        />
        <Metric
          label="Candidate relationships"
          value={traversal.candidate_relationships_examined}
          hint={`${traversal.starting_node_outgoing_relationships} leave the start node`}
        />
        <Metric
          label="Evidence-supported"
          value={traversal.evidence_supported_relationships}
          hint="Documented and not inferred"
        />
        <Metric
          label="Inferred"
          value={traversal.inferred_relationships}
          hint="Mechanistic bridges without a direct citation"
        />
        <Metric
          label="Rejected relationships"
          value={traversal.rejected_relationships}
          hint="Filtered during traversal"
        />
        <Metric
          label="Paths enumerated"
          value={traversal.paths_enumerated}
          hint={`${traversal.adverse_outcome_nodes_total} adverse outcome nodes`}
        />
        <Metric
          label="Causal relationships"
          value={graph.causal_relationships_retained}
          hint={`${graph.nodes_total} nodes · ${graph.relationships_total} relationships`}
        />
        <Metric
          label="Related graph nodes"
          value={related?.count ?? 0}
          hint="Keyword or category matches, connected or not"
        />
      </div>

      {why ? (
        <div className="mt-3 rounded-md border border-[color-mix(in_srgb,var(--warning)_30%,transparent)] bg-[var(--warning-soft)] px-3.5 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-semibold text-[var(--text-1)]">Why no pathway was generated</span>
            <Badge tone="amber">{why.code.replace(/_/g, " ")}</Badge>
          </div>
          <p className="mt-1 text-[11.5px] leading-relaxed text-[var(--text-2)]">{why.message}</p>
        </div>
      ) : null}

      {decomposition ? (
        <div className="mt-3 border-t border-[var(--border)] pt-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="eyebrow">Intervention decomposition → graph mapping</div>
            <span className="num text-[9.5px] text-[var(--text-3)]">
              {decomposition.matching_summary.mechanisms_total ?? 0} mechanism(s) ·{" "}
              {decomposition.matching_summary.mechanisms_with_matched_nodes ?? 0} mapped ·{" "}
              {decomposition.matching_summary.matched_nodes_total ?? 0} node(s)
            </span>
          </div>
          <p className="mt-1 text-[10.5px] leading-relaxed text-[var(--text-3)]">
            Original intervention:{" "}
            <span className="font-medium text-[var(--text-2)]">
              {decomposition.original_intervention.label ?? "unmatched"}
            </span>
            . Mappings are interpretations of project activities. They never create a graph edge and never
            raise evidence coverage.
          </p>
          <div className="mt-2 space-y-1.5">
            {decomposition.mechanisms.map((mechanism) => (
              <MechanismRow key={mechanism.id} mechanism={mechanism} />
            ))}
          </div>
          {outcome?.mechanism_mapping_note || decomposition.notes.length ? (
            <p className="mt-2 text-[10px] leading-relaxed text-[var(--text-3)]">
              {outcome?.mechanism_mapping_note ?? decomposition.notes[0]}
            </p>
          ) : null}
        </div>
      ) : null}

      {rejectedReasons.length ? (
        <div className="mt-3">
          <div className="eyebrow mb-1">Relationship rejection reasons</div>
          <ul className="space-y-1">
            {rejectedReasons.map(([reason, count]) => (
              <li key={reason} className="flex justify-between gap-3 text-[10.5px] text-[var(--text-2)]">
                <span>{reason}</span>
                <span className="num shrink-0 text-[var(--text-3)]">{count}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {terminalReasons.length ? (
        <div className="mt-3">
          <div className="eyebrow mb-1">Traversal stop reasons</div>
          <ul className="space-y-1">
            {terminalReasons.map(([reason, count]) => (
              <li key={reason} className="flex justify-between gap-3 text-[10.5px] text-[var(--text-2)]">
                <span>{reason.replace(/_/g, " ")}</span>
                <span className="num shrink-0 text-[var(--text-3)]">{count}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {related?.sample.length ? (
        <div className="mt-3 border-t border-[var(--border)] pt-3">
          <div className="eyebrow mb-1.5">
            Related graph nodes (out / in relationships)
          </div>
          <div className="flex flex-wrap gap-1.5">
            {related.sample.map((node) => (
              <NodeChip key={node.id} node={node} />
            ))}
          </div>
          <p className="mt-1.5 text-[10px] leading-relaxed text-[var(--text-3)]">
            Category-matching nodes can exist while having no edges from the selected intervention. That is an
            evidence gap, not a pathway.
          </p>
        </div>
      ) : null}

      {filtered.length ? (
        <div className="mt-3 border-t border-[var(--border)] pt-3">
          <div className="eyebrow mb-1">Graph filters applied</div>
          <ul className="space-y-1">
            {filtered.map(([reason, count]) => (
              <li key={reason} className="flex justify-between gap-3 text-[10.5px] text-[var(--text-2)]">
                <span>{reason.replace(/_/g, " ")}</span>
                <span className="num shrink-0 text-[var(--text-3)]">{count}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {outcome?.evidence_coverage_note ? (
        <p className="mt-3 text-[10.5px] leading-relaxed text-[var(--text-3)]">
          {outcome.evidence_coverage_note}
        </p>
      ) : null}

      {outcome?.research_needs.length ? (
        <div className="mt-3 rounded-md border border-[var(--border)] px-3.5 py-3">
          <div className="eyebrow mb-1.5">Evidence research needed</div>
          <ul className="space-y-1.5">
            {outcome.research_needs.map((need, index) => (
              <li key={index} className="flex gap-2 text-[11px] leading-relaxed text-[var(--text-2)]">
                <span className="num mt-0.5 shrink-0 text-[10px] text-[var(--text-3)]">
                  {String(index + 1).padStart(2, "0")}
                </span>
                {need}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[10px] leading-relaxed text-[var(--text-3)]">
            These are research tasks, not findings. No relationship is added without a retrieved source and verbatim
            excerpt.
          </p>
        </div>
      ) : null}

      {diagnostics.scenario_runs_note ? (
        <p className="mt-3 text-[10.5px] leading-relaxed text-[var(--text-3)]">
          {diagnostics.scenario_runs_note}
        </p>
      ) : null}
    </section>
  );
}
