import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "../../components/Icons";
import {
  Badge,
  EmptyState,
  InfoNote,
  SectionHeading,
  StatTile,
} from "../../components/ui";
import { formatNumber, titleCase } from "../../lib/format";
import type { WorkspaceBundle } from "./types";

const SOURCE_TONE: Record<string, "green" | "blue" | "amber" | "neutral"> = {
  journal_article: "blue",
  review: "green",
  report: "amber",
  dataset: "green",
  book_chapter: "neutral",
  conference_paper: "neutral",
};

export function EvidenceTab({ data }: { data: WorkspaceBundle }) {
  const [search, setSearch] = useState("");
  const evidence = data.report.evidence;

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return evidence;
    return evidence.filter(
      (item) =>
        item.title.toLowerCase().includes(term) ||
        item.authors.join(" ").toLowerCase().includes(term) ||
        (item.venue ?? "").toLowerCase().includes(term) ||
        (item.doi ?? "").toLowerCase().includes(term),
    );
  }, [evidence, search]);

  const citedEdges = evidence.reduce((total, item) => total + item.cited_edges, 0);
  const pathwayUses = evidence.reduce((total, item) => total + item.used_by_pathway_count, 0);
  const types = new Set(evidence.map((item) => item.source_type));

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <StatTile label="Cited sources" value={evidence.length} />
        <StatTile label="Cited links" value={citedEdges} hint="Distinct graph edges in pathways" />
        <StatTile label="Pathway usages" value={pathwayUses} accent />
        <StatTile label="Source types" value={types.size} hint="Bibliographic categories" />
      </div>

      <section className="panel">
        <SectionHeading
          title="Evidence attached to generated pathways"
          hint="Only sources cited by at least one edge in this assessment's pathways appear here."
          action={
            <Link to="/evidence" className="link text-[11.5px]">
              Open evidence explorer →
            </Link>
          }
        />

        <div className="relative mb-3">
          <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-3)]">
            <Icon name="search" size={14} />
          </span>
          <input
            className="input !pl-8"
            placeholder="Search title, authors, venue or DOI"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="Search cited evidence"
          />
        </div>

        {filtered.length === 0 ? (
          <EmptyState
            icon="book"
            title={evidence.length ? "No sources match this search" : "No cited evidence yet"}
            description={
              evidence.length
                ? "Clear the search field to see all sources cited by this assessment."
                : "Pathways with documented links will list their sources here after discovery runs."
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="table-base">
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Type</th>
                  <th>Coverage</th>
                  <th className="text-right">Edges</th>
                  <th className="text-right">Pathways</th>
                  <th className="text-right">Link</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((item) => (
                  <tr key={item.document_id}>
                    <td>
                      <Link
                        to={`/evidence?doc=${item.document_id}`}
                        className="block max-w-[420px]"
                      >
                        <span className="block text-[12px] font-medium leading-snug hover:text-[var(--primary)]">
                          {item.title}
                        </span>
                        <span className="mt-0.5 block truncate text-[10.5px] text-[var(--text-3)]">
                          {item.authors.slice(0, 3).join(", ")}
                          {item.authors.length > 3 ? " et al." : ""}
                          {item.year ? ` · ${item.year}` : ""}
                          {item.venue ? ` · ${item.venue}` : ""}
                        </span>
                      </Link>
                    </td>
                    <td>
                      <Badge tone={SOURCE_TONE[item.source_type] ?? "neutral"}>
                        {item.data_type}
                      </Badge>
                    </td>
                    <td className="text-[10.5px] text-[var(--text-2)]">
                      {item.geographic_coverage ?? "Not stated"}
                    </td>
                    <td className="num text-right text-[11px]">{item.cited_edges}</td>
                    <td className="num text-right text-[11px]">{item.used_by_pathway_count}</td>
                    <td className="text-right">
                      {item.doi ? (
                        <a
                          href={`https://doi.org/${item.doi}`}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[10.5px] text-[var(--primary)] hover:underline"
                        >
                          DOI <Icon name="external" size={11} />
                        </a>
                      ) : (
                        <span className="text-[10px] text-[var(--text-3)]">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-3 text-[10px] text-[var(--text-3)]">
          {filtered.length} of {evidence.length} sources shown. Bibliographic metadata and abstracts
          are real; graph links are curated demo relationships unless marked otherwise.
        </p>
      </section>

      <InfoNote tone="neutral">
        <strong className="font-semibold">Traceability.</strong> Each pathway stores the identifiers
        of the graph edges it traversed. Evidence coverage counts pathways whose links carry
        documented support. {titleCase("inferred")} bridges are always labelled in the pathway view.
      </InfoNote>
    </div>
  );
}
