import { useState } from "react";
import { api } from "../lib/api";
import type { RagResponse } from "../lib/types";
import { ErrorBanner, EmptyState, PageHeader, Panel } from "../components/Panels";
import { Tag } from "../components/Badges";

const EXAMPLES = [
  "What does the evidence say about afforestation and streamflow?",
  "How does forest cover affect dry-season water yield in the Himalaya?",
  "What are the downstream consequences of flood embankments?",
];

export default function Assistant() {
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(5);
  const [result, setResult] = useState<RagResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function ask(text?: string) {
    const question = (text ?? query).trim();
    if (question.length < 3) return;
    setQuery(question);
    setBusy(true);
    setError(null);
    try {
      setResult(await api.rag({ query: question, top_k: topK }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Evidence assistant"
        title="Answers bound to retrieved passages."
        description="When a provider is configured, the answer is synthesized only from retrieved passages and rejected unless it cites chunk identifiers. Otherwise the assistant stays extractive: quotation-only, no novel causal conclusion."
      />

      <ErrorBanner message={error} />

      <div className="grid gap-5 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <Panel title="Ask the evidence base">
            <div className="p-4">
              <textarea
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                rows={4}
                className="input resize-y"
                placeholder="Ask about a mechanism, region, intervention or contradictory evidence…"
              />
              <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-[11px] text-slate-500">
                  <span>Passages</span>
                  <select
                    value={topK}
                    onChange={(event) => setTopK(Number(event.target.value))}
                    className="input !w-16 !py-1 text-xs"
                  >
                    {[3, 5, 8, 12].map((value) => (
                      <option key={value} value={value}>
                        {value}
                      </option>
                    ))}
                  </select>
                </div>
                <button type="button" className="btn-primary" disabled={busy || query.trim().length < 3} onClick={() => ask()}>
                  {busy ? "Retrieving…" : "Retrieve & answer"}
                </button>
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {EXAMPLES.map((example) => (
                  <button
                    key={example}
                    type="button"
                    onClick={() => ask(example)}
                    className="rounded-full border border-ink-600 px-2.5 py-1 text-[10px] text-slate-500 transition hover:border-moss-600/40 hover:text-moss-400"
                  >
                    {example}
                  </button>
                ))}
              </div>
            </div>
          </Panel>

          <div className="mt-4">
            {result ? (
              <div className="space-y-4">
                <Panel
                  title="Answer"
                  actions={
                    <div className="flex gap-1.5">
                      <Tag tone="moss">{result.mode}</Tag>
                      {result.provider_model ? <Tag tone="blue">{result.provider_model}</Tag> : null}
                      <Tag>{result.citations.length} citations</Tag>
                    </div>
                  }
                >
                  <div className="whitespace-pre-wrap p-5 text-xs leading-relaxed text-slate-300">
                    {result.answer}
                  </div>
                  <div className="border-t border-ink-800 px-5 py-3 text-[10px] leading-relaxed text-slate-500">
                    {result.caveat}
                  </div>
                </Panel>

                <Panel title="Retrieved passages">
                  <div className="divide-y divide-ink-800/60">
                    {result.citations.map((citation, index) => (
                      <div key={citation.chunk_id} className="px-5 py-4">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-[10px] text-moss-400">[{index + 1}]</span>
                          <span className="text-xs font-medium text-slate-200">{citation.document_title}</span>
                          <span className="text-[10px] text-slate-500">
                            {citation.authors.slice(0, 2).join(", ")}
                            {citation.authors.length > 2 ? " et al." : ""} · {citation.year ?? "n.d."}
                          </span>
                          <span className="ml-auto font-mono text-[9px] text-slate-600">
                            relevance {citation.score.toFixed(3)}
                          </span>
                        </div>
                        <p className="mt-2 text-[11px] leading-relaxed text-slate-400">“{citation.excerpt}”</p>
                        <div className="mt-1.5 flex flex-wrap gap-3 font-mono text-[9px] text-slate-600">
                          <span>{citation.page ?? "page unknown"}</span>
                          {citation.doi ? <span>{citation.doi}</span> : <span>no DOI</span>}
                        </div>
                      </div>
                    ))}
                  </div>
                </Panel>
              </div>
            ) : (
              <Panel>
                <EmptyState
                  title="No query yet"
                  detail="Ask a question or use an example. Every answer is limited to the indexed passages shown."
                />
              </Panel>
            )}
          </div>
        </div>

        <div className="space-y-4">
          <Panel title="Mode behavior">
            <div className="space-y-3 p-4 text-[11px] leading-relaxed text-slate-500">
              <div>
                <div className="text-xs text-slate-300">Deterministic local</div>
                Hash embeddings plus token overlap retrieve passages; the answer is quotation-only. No
                external provider is called.
              </div>
              <div>
                <div className="text-xs text-slate-300">Optional provider mode</div>
                If configured, an OpenAI-compatible model synthesizes an answer from the top passages. The
                response is rejected unless it includes citation identifiers.
              </div>
            </div>
          </Panel>
          <Panel title="Boundaries">
            <ul className="space-y-2 p-4 text-[11px] leading-relaxed text-slate-500">
              <li>· Retrieval similarity is not evidential strength.</li>
              <li>· Abstract-only records cannot support full-text claims.</li>
              <li>· A quotation can be accurate and still not generalize to Nepal.</li>
              <li>· Contradictory passages must be weighed, not averaged away.</li>
            </ul>
          </Panel>
        </div>
      </div>
    </div>
  );
}
