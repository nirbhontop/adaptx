# Evaluation

This document reports what has been measured, what has not, and how to reproduce each result.
The central claim is deliberately narrow: PARADOX is **internally consistent and
provenance-checkable**, not scientifically validated.

## 1. Curation regression benchmark

`backend/app/data/benchmark_relationships.json` contains 48 relationships. Each entry names a
graph edge, its expected direction and polarity, the expected DOI, and an excerpt that must
appear verbatim in the cited abstract.

`scripts/evaluate_benchmark.py` checks five things per relationship:

1. The edge exists (by ID, falling back to source/target/relation/polarity).
2. Relation type and polarity match the benchmark.
3. The cited document exists and its DOI matches.
4. The benchmark excerpt appears, whitespace-normalized, inside the document abstract.
5. It also runs six pathway invariants against the seeded analyses.

### Latest result (`reports/benchmark.json`)

| Metric | Value |
| --- | --- |
| Benchmark relationships | 48 |
| Edges found | 48 / 48 |
| Citation match | 48 / 48 |
| Verbatim excerpt match | 48 / 48 |
| Integrity rate | **1.00** |
| Inferred edges in graph | 15 |
| Inferred-labelling rate on inference-class edges | **1.00** |
| Pathway invariant cases | 6 / 6 passed |
| Overall | **pass** |

Pathway invariants verified:

| Case | Result |
| --- | --- |
| Nepal Middle Hills forest–water pathway | top classification `indirectly_supported` |
| Forest analysis includes a verification case | `hypothesis_requiring_verification` present |
| Karnali hydropower sediment pathway | 1 matching pathway |
| Karnali biodiversity pathway | verification class present |
| Terai embankment contradiction detection | `contradicted_by_evidence` present |
| Terai downstream risk pathway | 4 matching pathways |

Reproduce:

```powershell
cd paradox
python scripts/evaluate_benchmark.py --json reports/benchmark.json
```

Exit code 0 means pass.

**What this proves:** the curated graph retains its citations, directions and quoted text
across seeding and code changes. It is a regression suite for curation integrity.

**What this does not prove:** that the 48 relationships are true, that the classifier is
scientifically correct, or that the demo parameter ranges resemble any real site. The
benchmark was curated by the same process that built the graph, so it is not an independent
holdout.

## 2. Test suite

`backend/tests` holds 28 tests covering:

- Health, system status and the mixed-type modes contract.
- Document listing, detail and 404 handling.
- Upload extraction: deterministic rules, provider success with verified excerpts, provider failure
  fallback, and `use_llm=false` ignoring a configured provider.
- Graph filtering, node detail and gap output.
- Analysis extraction, creation, run, pathway listing, review transitions.
- RAG query citation shape.
- Simulation determinism (same seed → same medians) and bounds.
- Pareto frontier monotonicity and seed reproducibility.
- Seed idempotency (running twice does not duplicate rows).
- Provider client: JSON-mode fallback, 429 retry, empty-content error, single-element array unwrap.

Run:

```powershell
cd paradox/backend
python -m pytest tests -q
```

Latest run: **28 passed**. Note: in some PowerShell configurations pytest exits with code 1
because of `NativeCommandError` wrapping while the report still reads `28 passed`; treat the
report line as authoritative and inspect stderr if the wrapper fires.

## 3. Pipeline behaviour observed in the demo workspace

| Check | Observation |
| --- | --- |
| Seeded documents | 31 real OpenAlex/Crossref records; several metadata-only |
| Seeded nodes / edges | 93 / 79 |
| Inferred edges | 15, all flagged `is_inferred` |
| Edges without a direct document | 24, surfaced as unsupported links |
| Forest analysis pathways | 7; top score 29.7, `indirectly_supported` |
| Hydropower analysis pathways | 3 |
| Terai analysis pathways | 4, including one `contradicted_by_evidence` |
| Scenario determinism | Same seed and inputs reproduce identical medians |
| Pareto comparison | Returns non-dominated set; no single winner asserted |
| Retrieval | Returns verbatim excerpts with document IDs |
| Bounded search | Candidate cap and hop limit reported in provenance |

The presence of `hypothesis_requiring_verification` and `contradicted_by_evidence` cases in the
demo is deliberate: the system must be able to say "not established" and "evidence points the
other way," not only produce plausible chains.

## 4. Frontend verification

The built frontend was exercised in a live browser against the running API:

- Public site at `/`: live consequence receipt from `/api/analyses/{id}/pathways`, Field/Lab
  toggle, Nepal site switching, quickstart tabs and the provider check button.
- Workbench at `/dashboard`: metrics, recent analyses, Nepal site cards.
- Analysis detail: pathways, score decomposition, review actions, scenario lab, comparison.
- Evidence library: list, detail, upload with extraction-mode provenance.
- Graph explorer: canvas render, filters, node detail, gap panel.
- Evidence assistant: query, provider model display and citation display.
- Methods page.

All workbench routes (`/dashboard`, `/analyses`, `/analyses/new`, analysis detail, `/evidence`,
`/graph`, `/assistant`, `/methods`) were checked after the Field/Lab restyle: correct page headings,
no horizontal overflow at a 912 px viewport, no uncaught console errors, and no low-contrast text
flags in either mode. Screenshots were not relied on as proof because the test browser window was
not visible; DOM content, computed styles and network responses were checked instead.

## 5. Not evaluated

| Area | Status |
| --- | --- |
| External scientific validity | Not assessed — would require domain-expert adjudication of pathways |
| Inter-rater reliability | Single reviewer; no kappa measured |
| Provider answer grounding | Structurally tested: bracket-citation check with one corrective re-ask, then extractive fallback. Claim-level correctness still needs source review |
| Relationship-level LLM extraction | Implemented and unit-tested with excerpt verification and rule fallback; scientific quality of extracted edges is not assessed |
| Site calibration | Demo ranges are estimates, not measurements |
| Retrieval quality vs. ANN baseline | No benchmark of recall@k on a labelled query set |
| Scale | 31 documents; no load test at thousands of chunks |
| Docker image | Files present; image build not executed in this environment |

## 6. Provider verification (12 December 2026)

Four free OpenAI-compatible endpoints were tested against the real client path with
`scripts/check_llm.py` (one JSON extraction, schema-validated). Keys were supplied for local
testing and stored only in the gitignored `.env`.

| Provider | Model | Latency | Result |
| --- | --- | --- | --- |
| Google AI Studio | `gemini-3.5-flash` | 4.8 s | pass |
| Groq | `openai/gpt-oss-120b` | 1.6 s | pass |
| OpenRouter | `nvidia/nemotron-3.5-lightning:free` | 22.4 s | pass (after upstream 429 on a Gemma free route) |
| NVIDIA NIM | `nvidia/nemotron-3.5-lightning-30b-a3b` | 16.6 s | pass |

The Google key exposed `gemini-3.5-flash`, `gemini-3.1-flash-lite`, `gemini-2.5-flash` and
related models, but not the Gemini 4 family; availability depends on the key's tier.

Live application checks with Gemini active:

- `POST /api/analyses/extract` returned `extraction_mode: llm-provider` with a validated draft.
- `POST /api/documents/ingest` with `use_llm=true` returned extraction provenance
  `llm-provider` / `gemini-3.5-flash` and four excerpt-verified candidate relationships; the same
  file with `use_llm=false` used `deterministic-local` and produced two relationships. Cleanup
  returned the library to its pre-check counts (31 documents, 79 relationships).
- `POST /api/rag/query` returned `provider-grounded` with sentence-level chunk ids on retry.
- When retrieved passages did not answer the question, the model answered "insufficient
  evidence" and still cited the passage — the intended behaviour.
- If the provider drops citation markers twice, retrieval falls back to extractive quotations.

This confirms the wiring, not the scientific quality of provider output.

## 7. Suggested next evaluation steps

1. Independent curation of a held-out relationship set by someone who did not build the graph,
   then report precision/recall of edge extraction against it.
2. Domain-expert adjudication of the top 20 demo pathways with a documented rubric and two
   raters, reporting agreement.
3. A provider-mode evaluation with a pinned model: measure citation-presence rate, excerpt-match
   rate and schema-valid rate over a fixed question set.
4. Retrieval recall@k against manually labelled relevant chunks.
5. A scale test at 5k+ chunks to justify the ANN upgrade path.
