# Evaluation

This document reports what has been measured, what has not, and how to reproduce each result.
The central claim is deliberately narrow: ADAPT-X is **internally consistent and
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
| Inferred edges in graph | 53 |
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

`backend/tests` holds 83 tests covering:

- Health, system status and the mixed-type modes contract.
- Document listing, detail and 404 handling.
- Upload extraction: deterministic rules, provider success with verified excerpts, provider failure
  fallback, and `use_llm=false` ignoring a configured provider.
- Upload runtime: the ingest route runs off the event loop, provider extraction honours its chunk
  cap and stops when the wall-clock budget is spent.
- Graph filtering, node detail and gap output.
- Analysis extraction, creation, run, pathway listing, review transitions.
- RAG query citation shape.
- Simulation determinism (same seed → same medians) and bounds.
- Correlated uncertainty: seeded reproducibility, triangular bounds, target-versus-realised
  Spearman dependence, independent-mode near-zero dependence and API validation.
- Counterfactual frames: baseline zero row, stress offsets, climate-stressed variants, seeded
  equality and persisted history.
- Geographic transferability: scope classification, monotone down-weighting, per-edge weights and
  pathway summaries.
- Validation: blinded export columns, honest empty state, CSV import/upsert, malformed-sheet
  rejection, binary mapping, consensus, Cohen's kappa and Fleiss' kappa.
- Authentication: env user parsing, credential checks, token round-trip, tamper, expiry, removed
  user, role hierarchy and middleware enforcement of 401/403/404.
- Pareto frontier monotonicity and seed reproducibility.
- Seed idempotency (running twice does not duplicate rows).
- Provider client: JSON-mode fallback, 429 retry, empty-content error, single-element array unwrap.
- Live research: retrieval success feeding simulation inputs, total retrieval failure, provider rate
  limits, invalid URLs, duplicate DOIs, missing publication dates, stale sources, geographic
  mismatch, conflicting claims, rejected provider proposals, malformed provider responses, disabled
  mode, cache expiry, analysis-scoped graph edges and URL validation.

Run:

```powershell
cd paradox/backend
python -m pytest tests -q
```

Latest run: **83 passed**. Note: in some PowerShell configurations pytest exits with code 1
because of `NativeCommandError` wrapping while the report still reads `83 passed`; treat the
report line as authoritative and inspect stderr if the wrapper fires.

## 3. Pipeline behaviour observed in the demo workspace

| Check | Observation |
| --- | --- |
| Seeded documents | 38 real OpenAlex/Crossref records plus curated demo metadata; several metadata-only |
| Seeded nodes / edges | 239 / 188 |
| Inferred edges | 53, all flagged `is_inferred` |
| Edges without a direct document | 62, surfaced as unsupported links |
| Forest analysis pathways | 7; top score 29.7, `indirectly_supported` |
| Hydropower analysis pathways | 3 |
| Terai analysis pathways | 4, including one `contradicted_by_evidence` |
| Kathmandu drainage pathways | 3; all `insufficient_evidence` (weak-evidence case) |
| Himalayan roads pathways | 6; top `hypothesis_requiring_verification` |
| Scenario determinism | Same seed and inputs reproduce identical medians |
| Pareto comparison | Returns non-dominated set; no single winner asserted |
| Retrieval | Returns verbatim excerpts with document IDs |
| Bounded search | Candidate cap and hop limit reported in provenance |

The presence of `hypothesis_requiring_verification` and `contradicted_by_evidence` cases in the
demo is deliberate: the system must be able to say "not established" and "evidence points the
other way," not only produce plausible chains.

## 4. Frontend verification

The built frontend was exercised in a live browser against the running API:

- Dashboard: real metrics, recent assessments, Nepal site map and risk signals.
- Proposal register and intervention intake: extraction, review fields, map picking, validation,
  persistence and immediate pathway discovery.
- Assessment workspace: all seven tabs, pathway review transitions, risk screening, scenario
  simulation, alternative comparison, cited evidence and report preview.
- Scenario laboratory: assessment selection, seeded simulation, history, Pareto comparison,
  correlated-versus-independent switch, realised correlation table and counterfactual frames.
- Independent validation: assessment selection, honest empty state, blinded CSV export and the
  import form.
- Evidence explorer: search/filter, record detail with cited edges, upload ingestion.
- Causal graph explorer: canvas render, node inspector, filters, gap panel.
- Reports: report register and print-ready report view with print CSS.
- Methods: live system status and documented limits.

Pathway cards were verified to show per-edge geography and applicability percentages once the
backend was rebuilt. Authentication screens and middleware were exercised through the API test
suite; the login page builds but was not manually signed in during the recorded browser pass.

All routes (`/dashboard`, `/assessments`, `/assessments/new`, `/assessments/:id`, `/validation`,
`/graph`, `/scenario-lab`, `/evidence`, `/reports`, `/reports/:id`, `/methods`) were checked with no
uncaught console errors. Node selection, scenario runs, comparisons, bundle loads, theme switching and print
stylesheet application were exercised directly. Screenshots were not relied on as proof because the
test browser window was not visible; DOM content, computed styles and network responses were
checked instead.

## 5. Not evaluated

| Area | Status |
| --- | --- |
| External scientific validity | Not assessed — would require domain-expert adjudication of pathways |
| Inter-rater reliability | Workflow and kappa math implemented and unit-tested; no external reviewer has completed the blinded sheet, so no empirical kappa is reported |
| Dependence calibration | Copula pairs are demo elicitations; no local covariance data fitted |
| Climate baseline offsets | Demo screening values, not downscaled projections |
| Geographic transfer weights | Fixed conventions, not empirically estimated |
| Authentication | Token, expiry, revocation and role paths unit/integration tested; no external penetration test or multi-user load test |
| Provider answer grounding | Structurally tested: bracket-citation check with one corrective re-ask, then extractive fallback. Claim-level correctness still needs source review |
| Relationship-level LLM extraction | Implemented and unit-tested with excerpt verification and rule fallback; scientific quality of extracted edges is not assessed |
| Site calibration | Demo ranges are estimates, not measurements |
| Retrieval quality vs. ANN baseline | No benchmark of recall@k on a labelled query set |
| Scale | 38 documents; no load test at thousands of chunks |
| Docker image | Multi-stage build with pinned base images and non-root runtime; image build not executed in this environment |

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
  returned the library to its pre-check counts.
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
