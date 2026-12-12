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

`backend/tests` holds 23 tests covering:

- Health and system status.
- Document listing, detail and 404 handling.
- Graph filtering, node detail and gap output.
- Analysis extraction, creation, run, pathway listing, review transitions.
- RAG query citation shape.
- Simulation determinism (same seed → same medians) and bounds.
- Pareto frontier monotonicity and seed reproducibility.
- Seed idempotency (running twice does not duplicate rows).

Run:

```powershell
cd paradox/backend
python -m pytest tests -q
```

Latest run: **23 passed**. Note: in some PowerShell configurations pytest exits with code 1
because of `NativeCommandError` wrapping while the report still reads `23 passed`; treat the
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

- Dashboard metrics, recent analyses, Nepal site cards.
- Analysis detail: pathways, score decomposition, review actions, scenario lab, comparison.
- Evidence library: list, detail, upload.
- Graph explorer: canvas render, filters, node detail, gap panel.
- Evidence assistant: query and citation display.
- Methods page.

Pages rendered with no uncaught console errors after the hook-order fix in `AnalysisDetail.tsx`.
Screenshots were not relied on as proof; DOM content and network responses were checked.

## 5. Not evaluated

| Area | Status |
| --- | --- |
| External scientific validity | Not assessed — would require domain-expert adjudication of pathways |
| Inter-rater reliability | Single reviewer; no kappa measured |
| LLM extraction quality | Provider path wired with JSON-mode fallback, one throttling retry and schema validation; run `scripts/check_llm.py` after configuring a key. No provider was available in the build environment, so live numbers are not reported. |
| Provider answer grounding | Same limitation; local extractive mode is the tested path |
| Site calibration | Demo ranges are estimates, not measurements |
| Retrieval quality vs. ANN baseline | No benchmark of recall@k on a labelled query set |
| Scale | 31 documents; no load test at thousands of chunks |
| Docker image | Files present; image build not executed in this environment |

These are stated so a reader can distinguish "tested and passing" from "designed and
untested."

## 6. Suggested next evaluation steps

1. Independent curation of a held-out relationship set by someone who did not build the graph,
   then report precision/recall of edge extraction against it.
2. Domain-expert adjudication of the top 20 demo pathways with a documented rubric and two
   raters, reporting agreement.
3. A provider-mode evaluation with a pinned model: measure citation-presence rate, excerpt-match
   rate and schema-valid rate over a fixed question set.
4. Retrieval recall@k against manually labelled relevant chunks.
5. A scale test at 5k+ chunks to justify the ANN upgrade path.
