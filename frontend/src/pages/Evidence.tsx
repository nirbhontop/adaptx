import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { formatDate, titleCase } from "../lib/format";
import type { DocumentDetail, DocumentSummary } from "../lib/types";
import { InferredBadge, Tag } from "../components/Badges";
import { EmptyState, ErrorBanner, Loading, PageHeader, Panel } from "../components/Panels";

export default function Evidence() {
  const [items, setItems] = useState<DocumentSummary[] | null>(null);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<DocumentDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [showIngest, setShowIngest] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function load(query?: string) {
    api
      .documents({ search: query || undefined })
      .then((response) => setItems(response.items))
      .catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    load();
  }, []);

  async function openDetail(id: string) {
    setLoadingDetail(true);
    setError(null);
    try {
      setSelected(await api.document(id));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoadingDetail(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Evidence library"
        title="Sources with provenance, not vibes."
        description="Metadata records are real OpenAlex/Crossref entries. Abstracts are the demo evidence layer; relationships derived from them are curated and labelled. Upload PDFs, text, Markdown or CSV to add searchable chunks."
        actions={
          <button type="button" className="btn-primary" onClick={() => setShowIngest((value) => !value)}>
            {showIngest ? "Close upload" : "Upload document"}
          </button>
        }
      />

      <ErrorBanner message={error} />

      {showIngest && <IngestForm onDone={(document) => { setShowIngest(false); load(); setSelected(document); }} />}

      <div className="grid gap-5 xl:grid-cols-5">
        <div className="xl:col-span-3">
          <Panel
            title="Indexed sources"
            subtitle={items ? `${items.length} records` : undefined}
            actions={
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  load(search);
                }}
                className="flex gap-1.5"
              >
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search titles…"
                  className="input !w-44 !py-1.5 text-xs"
                />
                <button type="submit" className="btn-ghost !px-3 !py-1.5 text-[11px]">
                  Search
                </button>
              </form>
            }
          >
            {!items ? (
              <Loading label="Loading evidence records" />
            ) : items.length === 0 ? (
              <EmptyState title="No records" detail="Try a broader search or upload a document." />
            ) : (
              <div className="max-h-[70vh] divide-y divide-ink-800/60 overflow-y-auto">
                {items.map((document) => (
                  <button
                    key={document.id}
                    type="button"
                    onClick={() => openDetail(document.id)}
                    className={`block w-full px-5 py-3.5 text-left transition hover:bg-ink-850/60 ${
                      selected?.id === document.id ? "bg-ink-850/80" : ""
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-xs font-medium leading-snug text-slate-200">
                          {document.title}
                        </div>
                        <div className="mt-1 text-[10px] text-slate-500">
                          {document.authors.slice(0, 3).join(", ")}
                          {document.authors.length > 3 ? " et al." : ""} · {document.year ?? "n.d."}
                          {document.venue ? ` · ${document.venue}` : ""}
                        </div>
                      </div>
                      <div className="flex shrink-0 flex-col items-end gap-1">
                        <Tag tone={document.is_demo ? "violet" : "blue"}>
                          {document.is_demo ? "demo record" : document.source_type}
                        </Tag>
                        <span className="font-mono text-[9px] text-slate-600">
                          {document.chunk_count} chunks · {document.relationship_count} links
                        </span>
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </Panel>
        </div>

        <div className="xl:col-span-2">
          {loadingDetail ? (
            <Panel>
              <Loading label="Loading record" />
            </Panel>
          ) : selected ? (
            <DocumentPanel document={selected} />
          ) : (
            <Panel>
              <EmptyState
                title="Select a source"
                detail="Open a record to inspect its abstract, indexed chunks, DOI and graph relationships."
              />
            </Panel>
          )}
        </div>
      </div>
    </div>
  );
}

function DocumentPanel({ document }: { document: DocumentDetail }) {
  return (
    <div className="space-y-4">
      <Panel title="Record">
        <div className="space-y-3 p-4">
          <h2 className="font-display text-lg leading-snug text-slate-100">{document.title}</h2>
          <div className="flex flex-wrap gap-1.5">
            {document.doi ? (
              <a
                className="chip border-moss-600/40 bg-moss-600/10 text-moss-400 hover:bg-moss-600/20"
                href={`https://doi.org/${document.doi}`}
                target="_blank"
                rel="noreferrer"
              >
                DOI ↗ {document.doi}
              </a>
            ) : (
              <Tag tone="amber">no DOI</Tag>
            )}
            {document.is_demo ? <Tag tone="violet">demo metadata</Tag> : <Tag tone="blue">{document.source_type}</Tag>}
            <Tag tone={document.extraction_mode === "llm-provider" ? "moss" : "neutral"}>
              {document.extraction_mode}
            </Tag>
            {document.extraction_model ? <Tag tone="blue">{document.extraction_model}</Tag> : null}
            {document.is_demo ? <Tag>abstract only</Tag> : null}
          </div>
          <div className="grid grid-cols-2 gap-2 text-[10px] text-slate-500">
            <div>Authors: {document.authors.join("; ") || "—"}</div>
            <div>Year: {document.year ?? "—"}</div>
            <div>Venue: {document.venue ?? "—"}</div>
            <div>License: {document.license ?? "not recorded"}</div>
          </div>
          <div>
            <div className="eyebrow mb-1">Abstract / indexed text</div>
            <p className="max-h-56 overflow-y-auto whitespace-pre-wrap text-[11px] leading-relaxed text-slate-400">
              {document.abstract || "No abstract available in the retrieved record."}
            </p>
          </div>
          {document.access_url ? (
            <a href={document.access_url} target="_blank" rel="noreferrer" className="link text-[11px]">
              Access record ↗
            </a>
          ) : null}
        </div>
      </Panel>

      <Panel title={`Chunks (${document.chunks.length})`}>
        <div className="max-h-64 space-y-2 overflow-y-auto p-3">
          {document.chunks.map((chunk) => (
            <div key={chunk.id} className="rounded-lg border border-ink-700/60 bg-ink-900/60 p-2.5">
              <div className="flex justify-between font-mono text-[9px] text-slate-600">
                <span>{chunk.page ?? `chunk ${chunk.chunk_index + 1}`}</span>
                <span>{chunk.embedding_model}</span>
              </div>
              <p className="mt-1 line-clamp-4 text-[10px] leading-relaxed text-slate-500">{chunk.content}</p>
            </div>
          ))}
        </div>
      </Panel>

      <Panel title={`Graph relationships (${document.relationships.length})`}>
        {document.relationships.length === 0 ? (
          <p className="px-4 py-6 text-center text-[11px] text-slate-600">
            No relationships reference this record directly.
          </p>
        ) : (
          <div className="max-h-72 divide-y divide-ink-800/60 overflow-y-auto">
            {document.relationships.map((relationship) => (
              <div key={relationship.id} className="px-4 py-2.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[10px] text-slate-300">
                    {relationship.source_label} → {relationship.target_label}
                  </span>
                  {relationship.is_inferred ? <InferredBadge /> : null}
                  <Tag>{relationship.evidence_class}</Tag>
                </div>
                <div className="mt-1 font-mono text-[9px] text-slate-600">
                  {relationship.page_ref ?? "no page"} · conf {relationship.confidence.toFixed(2)} ·{" "}
                  {formatDate(null)}
                </div>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}

function IngestForm({ onDone }: { onDone: (document: DocumentDetail) => void }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    title: "",
    authors: "",
    year: "",
    venue: "",
    doi: "",
    abstract: "",
    useLlm: true,
  });

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) {
      setError("Choose a PDF, TXT, MD or CSV file.");
      return;
    }
    setBusy(true);
    setError(null);
    const body = new FormData();
    body.append("file", file);
    if (form.title) body.append("title", form.title);
    if (form.authors) body.append("authors", form.authors);
    if (form.year) body.append("year", form.year);
    if (form.venue) body.append("venue", form.venue);
    if (form.doi) body.append("doi", form.doi);
    if (form.abstract) body.append("abstract", form.abstract);
    body.append("use_llm", form.useLlm ? "true" : "false");
    try {
      const document = await api.ingestDocument(body);
      onDone(document);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel className="mb-5" title="Ingest a document" subtitle="40 MB maximum; text is chunked with page anchors and embedded locally">
      <form onSubmit={submit} className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-3">
        <div className="sm:col-span-2 lg:col-span-3">
          <label className="label">File</label>
          <input
            ref={fileRef}
            type="file"
            accept=".pdf,.txt,.md,.markdown,.csv"
            className="input !py-1.5 file:mr-3 file:rounded file:border-0 file:bg-ink-700 file:px-2 file:py-1 file:text-[11px] file:text-slate-200"
          />
        </div>
        <div className="sm:col-span-2">
          <label className="label">Title (optional)</label>
          <input value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} className="input" />
        </div>
        <div>
          <label className="label">Year</label>
          <input value={form.year} onChange={(event) => setForm({ ...form, year: event.target.value })} className="input" />
        </div>
        <div className="sm:col-span-2">
          <label className="label">Authors (comma separated)</label>
          <input value={form.authors} onChange={(event) => setForm({ ...form, authors: event.target.value })} className="input" />
        </div>
        <div>
          <label className="label">Venue</label>
          <input value={form.venue} onChange={(event) => setForm({ ...form, venue: event.target.value })} className="input" />
        </div>
        <div className="sm:col-span-2">
          <label className="label">DOI (optional)</label>
          <input value={form.doi} onChange={(event) => setForm({ ...form, doi: event.target.value })} className="input" />
        </div>
        <div className="sm:col-span-2 lg:col-span-3">
          <label className="label">Abstract (optional)</label>
          <textarea value={form.abstract} onChange={(event) => setForm({ ...form, abstract: event.target.value })} rows={2} className="input" />
        </div>
        {error ? <p className="text-[11px] text-signal-red sm:col-span-2 lg:col-span-3">{error}</p> : null}
        <label className="flex items-start gap-2 text-[11px] text-slate-400 sm:col-span-2 lg:col-span-3">
          <input
            type="checkbox"
            checked={form.useLlm}
            onChange={(event) => setForm({ ...form, useLlm: event.target.checked })}
            className="mt-0.5 accent-[#5fa887]"
          />
          <span>
            Use the configured LLM for relationship extraction. Excerpts are verified against the source chunk;
            when no provider is configured or the call fails, the conservative rule extractor runs instead.
          </span>
        </label>
        <div className="flex items-center gap-2 sm:col-span-2 lg:col-span-3">
          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? "Ingesting…" : "Ingest & index"}
          </button>
          <span className="text-[10px] text-slate-600">
            Every relationship keeps its source page, excerpt and extraction method.
          </span>
        </div>
      </form>
    </Panel>
  );
}
