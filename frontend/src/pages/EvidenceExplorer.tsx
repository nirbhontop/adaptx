import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Icon } from "../components/Icons";
import {
  Badge,
  Button,
  DemoTag,
  EmptyState,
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
import { formatDate, titleCase } from "../lib/format";

const SOURCE_TYPES = [
  { value: "journal_article", label: "Journal article" },
  { value: "review", label: "Review" },
  { value: "report", label: "Technical report" },
  { value: "dataset", label: "Dataset" },
  { value: "pdf", label: "Uploaded PDF" },
  { value: "text", label: "Uploaded text" },
  { value: "markdown", label: "Uploaded markdown" },
];

export default function EvidenceExplorer() {
  useDocumentTitle("Evidence explorer");
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState("");
  const [sourceType, setSourceType] = useState("all");
  const [demoOnly, setDemoOnly] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const debouncedSearch = useDebounced(search, 300);
  const debouncedType = useDebounced(sourceType, 250);
  const debouncedDemo = useDebounced(demoOnly, 250);

  const list = useApi(
    () =>
      api.documents({
        search: debouncedSearch.trim() || undefined,
        source_type: debouncedType === "all" ? undefined : debouncedType,
        demo_only: debouncedDemo || undefined,
      }),
    [debouncedSearch, debouncedType, debouncedDemo],
  );

  const selectedId = params.get("doc");
  const detail = useApi(
    () => (selectedId ? api.document(selectedId) : Promise.resolve(null)),
    [selectedId],
  );

  useEffect(() => {
    setDeleteError(null);
  }, [selectedId]);

  function select(id: string) {
    const next = new URLSearchParams(params);
    next.set("doc", id);
    setParams(next, { replace: true });
  }

  async function removeDocument() {
    if (!selectedId || !detail.data || detail.data.is_demo) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.deleteDocument(selectedId);
      const next = new URLSearchParams(params);
      next.delete("doc");
      setParams(next, { replace: true });
      list.reload();
      detail.reload();
    } catch (cause) {
      setDeleteError(cause instanceof Error ? cause.message : "Could not remove this document.");
    } finally {
      setDeleting(false);
    }
  }

  const documents = list.data?.items ?? [];
  const demoCount = documents.filter((document) => document.is_demo).length;
  const linkedCount = documents.filter((document) => document.relationship_count > 0).length;
  const nodeLinks = documents.reduce((total, document) => total + document.relationship_count, 0);

  return (
    <div>
      <PageHeader
        eyebrow="Evidence library"
        title="Evidence explorer"
        description="Browse the bibliographic records behind the causal graph. Demo records carry curated abstract-level links; uploaded files are processed locally with deterministic extraction, or through the configured provider when enabled."
        actions={
          <Button
            variant={uploadOpen ? "secondary" : "primary"}
            onClick={() => setUploadOpen((value) => !value)}
            icon={<Icon name={uploadOpen ? "close" : "plus"} />}
          >
            {uploadOpen ? "Close upload" : "Add evidence"}
          </Button>
        }
      />

      {uploadOpen ? (
        <UploadPanel
          onUploaded={(id) => {
            setUploadOpen(false);
            select(id);
            list.reload();
          }}
        />
      ) : null}

      <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <StatTile label="Documents" value={list.data?.total ?? "—"} />
        <StatTile label="Demo records" value={demoCount} hint="Curated metadata, labelled" />
        <StatTile label="With graph links" value={linkedCount} accent />
        <StatTile label="Relationship records" value={nodeLinks} hint="Edges citing these documents" />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <section className="panel !p-0">
          <div className="space-y-2 border-b border-[var(--border)] p-3.5">
            <div className="relative">
              <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-3)]">
                <Icon name="search" size={14} />
              </span>
              <input
                className="input !pl-8"
                placeholder="Search title, abstract or author"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                aria-label="Search evidence documents"
              />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                className="select !w-auto flex-1"
                value={sourceType}
                onChange={(event) => setSourceType(event.target.value)}
                aria-label="Filter by source type"
              >
                <option value="all">All source types</option>
                {SOURCE_TYPES.map((type) => (
                  <option key={type.value} value={type.value}>
                    {type.label}
                  </option>
                ))}
              </select>
              <label className="flex cursor-pointer items-center gap-1.5 rounded-md border border-[var(--border)] px-2.5 py-2 text-[11px] text-[var(--text-2)]">
                <input
                  type="checkbox"
                  className="h-3.5 w-3.5 accent-[var(--primary)]"
                  checked={demoOnly}
                  onChange={(event) => setDemoOnly(event.target.checked)}
                />
                Demo records only
              </label>
            </div>
          </div>

          {list.loading ? (
            <div className="p-3.5">
              <LoadingState label="Loading evidence library" rows={5} />
            </div>
          ) : list.error ? (
            <div className="p-3.5">
              <ErrorState message={list.error} onRetry={list.reload} />
            </div>
          ) : documents.length === 0 ? (
            <div className="p-3.5">
              <EmptyState
                icon="book"
                title="No documents match"
                description="Adjust the search or filters, or add a new evidence record."
              />
            </div>
          ) : (
            <ul className="max-h-[640px] divide-y divide-[var(--border)] overflow-y-auto">
              {documents.map((document) => (
                <li key={document.id}>
                  <button
                    type="button"
                    onClick={() => select(document.id)}
                    className={`block w-full px-4 py-3 text-left transition ${
                      selectedId === document.id
                        ? "bg-[var(--primary-soft)]"
                        : "hover:bg-[var(--surface-2)]"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[12px] font-medium leading-snug">
                            {document.title}
                          </span>
                          {document.is_demo ? <DemoTag /> : null}
                        </div>
                        <div className="mt-0.5 truncate text-[10.5px] text-[var(--text-3)]">
                          {document.authors.slice(0, 2).join(", ")}
                          {document.authors.length > 2 ? " et al." : ""}
                          {document.year ? ` · ${document.year}` : ""}
                          {document.venue ? ` · ${document.venue}` : ""}
                        </div>
                        <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[9.5px] text-[var(--text-3)]">
                          <span className="badge badge-neutral !text-[9px]">{document.data_type}</span>
                          {document.relationship_count ? (
                            <span>{document.relationship_count} graph links</span>
                          ) : (
                            <span>no graph links</span>
                          )}
                          {document.used_by_pathway_count ? (
                            <span className="text-[var(--positive)]">
                              cited by {document.used_by_pathway_count} pathways
                            </span>
                          ) : null}
                        </div>
                      </div>
                      <span className="shrink-0 text-[var(--text-3)]">
                        <Icon name="chevronRight" size={14} />
                      </span>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="border-t border-[var(--border)] px-4 py-2.5 text-[10px] text-[var(--text-3)]">
            {documents.length} of {list.data?.total ?? 0} records shown. Filters run on the server.
          </div>
        </section>

        <section className="panel xl:sticky xl:top-[70px] xl:max-h-[740px] xl:overflow-y-auto">
          <SectionHeading
            title="Record detail"
            hint={detail.data?.is_demo ? "Curated demo metadata" : "Selected evidence source"}
            action={
              detail.data && !detail.data.is_demo ? (
                <Button
                  size="sm"
                  variant="ghost"
                  className="!text-[var(--danger)]"
                  onClick={removeDocument}
                  loading={deleting}
                  icon={<Icon name="trash" />}
                >
                  Remove
                </Button>
              ) : null
            }
          />
          {!selectedId ? (
            <p className="text-xs leading-relaxed text-[var(--text-3)]">
              Select a record to read its abstract, see the graph relationships derived from it, and
              inspect extracted text chunks.
            </p>
          ) : detail.loading ? (
            <LoadingState label="Loading record" rows={5} />
          ) : detail.error || !detail.data ? (
            <ErrorState
              message={detail.error ?? "Record detail is unavailable."}
              onRetry={detail.reload}
            />
          ) : (
            <div className="space-y-4">
              {deleteError ? (
                <p className="text-[11px] text-[var(--danger)]">{deleteError}</p>
              ) : null}
              <div>
                <h3 className="text-sm font-semibold leading-snug">{detail.data.title}</h3>
                <p className="mt-1 text-[10.5px] leading-relaxed text-[var(--text-3)]">
                  {detail.data.authors.join(", ") || "Unknown authors"}
                  {detail.data.year ? ` · ${detail.data.year}` : ""}
                  {detail.data.venue ? ` · ${detail.data.venue}` : ""}
                </p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <Badge tone="neutral">{detail.data.data_type}</Badge>
                  {detail.data.is_demo ? <DemoTag /> : <Badge tone="green">Uploaded</Badge>}
                  <Badge tone="neutral">{detail.data.geographic_coverage ?? "Coverage not stated"}</Badge>
                  <Badge tone="blue">{titleCase(detail.data.extraction_mode)}</Badge>
                </div>
                <div className="mt-2 flex flex-wrap gap-3 text-[10px] text-[var(--text-3)]">
                  <span className="num">{detail.data.chunk_count} chunks</span>
                  <span className="num">{detail.data.relationship_count} graph links</span>
                  <span className="num">{detail.data.used_by_pathway_count} pathway citations</span>
                  <span>Indexed {formatDate(detail.data.created_at)}</span>
                </div>
                <div className="mt-2 flex flex-wrap gap-3">
                  {detail.data.doi ? (
                    <a
                      href={`https://doi.org/${detail.data.doi}`}
                      target="_blank"
                      rel="noreferrer"
                      className="link inline-flex items-center gap-1 text-[10.5px]"
                    >
                      Publisher record <Icon name="external" size={11} />
                    </a>
                  ) : null}
                  {detail.data.url || detail.data.access_url ? (
                    <a
                      href={detail.data.access_url ?? detail.data.url ?? "#"}
                      target="_blank"
                      rel="noreferrer"
                      className="link inline-flex items-center gap-1 text-[10.5px]"
                    >
                      Access source <Icon name="external" size={11} />
                    </a>
                  ) : null}
                </div>
              </div>

              <div>
                <SectionHeading title="Abstract" />
                <p className="text-[11px] leading-relaxed text-[var(--text-2)]">
                  {detail.data.abstract || detail.data.abstract_excerpt || "No abstract recorded."}
                </p>
              </div>

              <div>
                <SectionHeading
                  title={`Graph relationships (${detail.data.relationships.length})`}
                  hint="Edges in the causal graph that cite this document"
                />
                {detail.data.relationships.length === 0 ? (
                  <p className="text-[11px] text-[var(--text-3)]">
                    No graph relationships were extracted from this record.
                  </p>
                ) : (
                  <ul className="space-y-1.5">
                    {detail.data.relationships.slice(0, 12).map((relationship) => (
                      <li
                        key={relationship.id}
                        className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2"
                      >
                        <div className="flex flex-wrap items-center gap-1 text-[10.5px]">
                          <span className="font-medium">{relationship.source_label}</span>
                          <Icon name="arrowRight" size={9} className="text-[var(--text-3)]" />
                          <span className="font-medium">{relationship.target_label}</span>
                          <Badge tone={relationship.polarity < 0 ? "red" : "green"}>
                            {relationship.relation_type}
                          </Badge>
                          {relationship.is_inferred ? <Badge tone="amber">inferred</Badge> : null}
                        </div>
                        <p className="mt-1 line-clamp-2 text-[10px] leading-relaxed text-[var(--text-2)]">
                          {relationship.excerpt}
                        </p>
                        <div className="mt-1 text-[9px] text-[var(--text-3)]">
                          {titleCase(relationship.evidence_class)} ·{" "}
                          {titleCase(relationship.evidence_strength)} evidence · confidence{" "}
                          {(relationship.confidence * 100).toFixed(0)}%
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {detail.data.chunks.length ? (
                <details>
                  <summary className="cursor-pointer text-[11px] font-medium text-[var(--text-2)]">
                    Extracted text chunks ({detail.data.chunks.length})
                  </summary>
                  <div className="mt-2 space-y-2">
                    {detail.data.chunks.slice(0, 4).map((chunk) => (
                      <div
                        key={chunk.id}
                        className="rounded-md border border-[var(--border)] px-2.5 py-2"
                      >
                        <div className="text-[9px] text-[var(--text-3)]">
                          Chunk {chunk.chunk_index + 1}
                          {chunk.page ? ` · page ${chunk.page}` : ""}
                        </div>
                        <p className="mt-1 line-clamp-4 text-[10px] leading-relaxed text-[var(--text-2)]">
                          {chunk.content}
                        </p>
                      </div>
                    ))}
                  </div>
                </details>
              ) : null}
            </div>
          )}
        </section>
      </div>

      <div className="mt-4">
        <InfoNote tone="amber">
          Demo records use real bibliographic metadata and abstracts with curated, abstract-level
          causal links. They are not local measurements and have not been expert-validated for any
          specific site.
        </InfoNote>
      </div>
    </div>
  );
}

function UploadPanel({ onUploaded }: { onUploaded: (id: string) => void }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [authors, setAuthors] = useState("");
  const [year, setYear] = useState("");
  const [venue, setVenue] = useState("");
  const [doi, setDoi] = useState("");
  const [abstract, setAbstract] = useState("");
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!busy) {
      setElapsed(0);
      return;
    }
    const timer = window.setInterval(() => setElapsed((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, [busy]);

  async function submit() {
    const file = fileRef.current?.files?.[0];
    if (!file) {
      setError("Choose a PDF, text, markdown or CSV file to ingest.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", file);
      if (title.trim()) form.append("title", title.trim());
      if (authors.trim()) form.append("authors", authors.trim());
      if (year.trim()) form.append("year", year.trim());
      if (venue.trim()) form.append("venue", venue.trim());
      if (doi.trim()) form.append("doi", doi.trim());
      if (abstract.trim()) form.append("abstract", abstract.trim());
      form.append("use_llm", "true");
      const document = await api.ingestDocument(form);
      setTitle("");
      setAuthors("");
      setYear("");
      setVenue("");
      setDoi("");
      setAbstract("");
      if (fileRef.current) fileRef.current.value = "";
      onUploaded(document.id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The file could not be ingested.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel>
      <SectionHeading
        title="Add an evidence record"
        hint="PDF, .txt, .md or .csv. Text is chunked, embedded locally, and candidate relationships are extracted."
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <label className="field-label" htmlFor="upload-file">
            File <span className="text-[var(--danger)]">*</span>
          </label>
          <input
            id="upload-file"
            ref={fileRef}
            type="file"
            accept=".pdf,.txt,.md,.markdown,.csv"
            className="input !py-2 text-[11px]"
          />
        </div>
        <div>
          <label className="field-label" htmlFor="upload-title">
            Title
          </label>
          <input
            id="upload-title"
            className="input"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Falls back to document metadata"
          />
        </div>
        <div>
          <label className="field-label" htmlFor="upload-authors">
            Authors
          </label>
          <input
            id="upload-authors"
            className="input"
            value={authors}
            onChange={(event) => setAuthors(event.target.value)}
            placeholder="Comma separated"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="field-label" htmlFor="upload-year">
              Year
            </label>
            <input
              id="upload-year"
              className="input"
              type="number"
              min={1800}
              max={2100}
              value={year}
              onChange={(event) => setYear(event.target.value)}
            />
          </div>
          <div>
            <label className="field-label" htmlFor="upload-doi">
              DOI
            </label>
            <input
              id="upload-doi"
              className="input"
              value={doi}
              onChange={(event) => setDoi(event.target.value)}
            />
          </div>
        </div>
        <div>
          <label className="field-label" htmlFor="upload-venue">
            Venue / publisher
          </label>
          <input
            id="upload-venue"
            className="input"
            value={venue}
            onChange={(event) => setVenue(event.target.value)}
          />
        </div>
        <div className="sm:col-span-2">
          <label className="field-label" htmlFor="upload-abstract">
            Abstract
          </label>
          <textarea
            id="upload-abstract"
            className="textarea min-h-[80px]"
            value={abstract}
            onChange={(event) => setAbstract(event.target.value)}
            placeholder="Optional, but improves relationship extraction."
          />
        </div>
      </div>
      {error ? <p className="mt-2 field-error">{error}</p> : null}
      <div className="mt-3 flex items-center gap-2">
        <Button variant="primary" onClick={submit} loading={busy} icon={<Icon name="download" />}>
          {busy ? `Ingesting file · ${elapsed}s` : "Ingest evidence"}
        </Button>
        <span className="text-[10.5px] text-[var(--text-3)]">
          Duplicate files are detected by content hash. Provider extraction is capped at 8
          chunks / 60 s per upload; the rest of the app stays responsive while it runs.
        </span>
      </div>
    </Panel>
  );
}
