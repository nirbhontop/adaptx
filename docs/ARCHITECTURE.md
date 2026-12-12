# Architecture

## 1. System shape

ADAPT-X is a single-deployable research and decision-support workspace:

```
React + TypeScript + Vite + Tailwind
                │  /api
                ▼
        FastAPI application
   ┌────────────┼─────────────────────┐
   │            │                     │
 routers     services              SQLAlchemy
 (10)        (17)                  SQLite / PostgreSQL
```

The backend serves the built frontend when `frontend/dist` exists, so production is one process
plus one database. In development, Vite proxies `/api` to port 8000.

## 1a. Frontend routes

- `/` redirects to `/dashboard`.
- `/dashboard` — overview with real metrics, recent assessments and the Nepal site map.
- `/assessments`, `/assessments/new`, `/assessments/:id` — register, intervention intake and the
  seven-tab workspace (overview, pathways, risk, scenarios, alternatives, evidence, report).
- `/graph` — causal graph explorer with node inspector and gap analysis.
- `/scenario-lab` — standalone seeded scenario and comparison bench.
- `/evidence` — searchable evidence explorer with detail and upload.
- `/reports`, `/reports/:id` — report register and print-ready report.
- `/methods` — pipeline, scoring, limitations and live runtime status.
- Both themes share `src/index.css` tokens: forest-green light default and a dark mode toggled by
  `html.dark`. The choice persists in `localStorage["adaptx-theme"]`.

## 2. Backend modules

| Module | Responsibility |
| --- | --- |
| `api/documents.py` | Evidence listing, detail, upload ingestion, deletion |
| `api/graph.py` | Filtered graph, node neighbourhood, co-occurrence gaps |
| `api/analyses.py` | Draft extraction, CRUD, pathway run, review workflow |
| `api/rag.py` | Grounded retrieval endpoint |
| `api/simulations.py` | Monte Carlo scenario, Pareto comparison, counterfactual frames |
| `api/validation.py` | Blinded export, CSV import, review CRUD, agreement summary |
| `api/auth.py` | Session state, login and logout |
| `api/dashboard.py` | Aggregated metrics, Nepal sites, simulation summary |
| `api/reports.py` | Report list and assembled decision-support report |
| `api/research.py` | Start/poll/apply live evidence research runs |
| `services/research/adapters.py` | SQLite TTL cache, URL validation, Nominatim, NASA POWER, OpenAlex, Crossref |
| `services/research/pipeline.py` | Research stages, source validation, evidence extraction, simulation inputs |
| `services/risk.py` | Deterministic risk screening summary over pathways |
| `services/ingestion.py` | PDF/TXT/MD/CSV extraction, chunking, embedding, provenance |
| `services/extraction.py` | Rule extraction; optional provider extraction with excerpt verification |
| `services/embeddings.py` | Deterministic hash embedder; optional Sentence Transformers |
| `services/retrieval.py` | Hybrid vector + token retrieval; extractive or provider answer |
| `services/llm.py` | OpenAI-compatible client, timeouts, JSON validation |
| `services/upd.py` | Bounded path enumeration, scoring, classification, geography weights |
| `services/simulation.py` | Correlated/independent Monte Carlo engine |
| `services/optimization.py` | Five-objective Pareto dominance and counterfactual framing |
| `services/validation.py` | Blinded CSV, import upsert, consensus, precision/recall, kappa |
| `services/auth.py` | Env users, signed cookies, role hierarchy, session checks |
| `services/seed.py` | Idempotent demo workspace seeding (five Nepal assessments) |

## 3. Data model

```
Document 1──n Chunk
Document 1──n Relationship
Node n──n Relationship (source/target)
Analysis 1──n Pathway
Analysis 1──n ScenarioRun
Analysis 1──n ComparisonRun
Analysis 1──n ValidationReview n──1 Pathway
Analysis 1──1 ResearchRun (optional)
ResearchCache (TTL-keyed raw retrieval responses)
Activity (append-only log)
```

Key integrity choices:

- `Chunk.embedding` is `LargeBinary` holding normalized float32 vectors.
- Every relationship may carry `document_id`, `chunk_id`, `page_ref`, `excerpt`, `conditions`,
  `geo_scope`, `temporal_scope`, `time_lag_years`, `contradicting_evidence` and
  `relationship_metadata`.
- `is_inferred` is a first-class boolean, not a UI annotation.
- Research-derived relationships store `relationship_metadata.analysis_scope`; traversal filters
  them to the owning analysis while curated edges stay unscoped and shared.
- `ResearchRun` stores its request, stage states, draft, sources, evidence, candidate relationships,
  climate, simulation inputs, missing items, notes and failures as JSON; nothing is recomputed from
  memory at read time.
- `ReviewStatus` is stored per pathway, with reviewer note and activity event.

## 4. Graph construction path

1. `ingest_demo_document` creates a metadata/abstract record and one embedded chunk.
2. `demo_nodes.json` loads typed nodes.
3. `demo_relationships.json` loads curated edges; `document_key` maps to `Document.id`, with
   mechanistic bridges intentionally carrying no document. The demo graph currently holds 239
   nodes and 188 relationships, including 53 explicitly inferred bridges.
4. Manual uploads create chunks and optionally conservative extracted edges; those edges always keep
   the source sentence and page. Uploads default to provider extraction when a model is configured
   (`use_llm=true`) and fall back to rules on provider failure; every edge records
   `extraction_method`, and the document summary reports `extraction_mode` / `extraction_model`.
5. Graph traversal is computed at query time from SQLAlchemy rows; no stale in-memory cache.

## 5. UPD pipeline

```
intervention node
   │  adjacency (causal relation types only, confidence ≥ 0.35)
   ▼
DFS simple paths, 2..5 hops, cap 40, no location/population/sector/ecosystem waypoints
   ▼
adverse outcome reached with positive net polarity
   ▼
score path (7 factors → composite index ×100)
   ▼
classify (6 labels) → persist Pathway + Activity
   ▼
API maps edges to citations and factor explanations
```

Enumeration is deterministic given the database; candidate order depends on stored insertion order
and edge confidence sorting. The result is bounded and reproducible, not exhaustive.

## 5a. Research pipeline

```
POST /api/research (queued)
   ▼
BackgroundTasks → execute_research (own DB session)
   ▼
understand → location (Nominatim) → climate (NASA POWER)
   → literature (OpenAlex, Crossref fallback)
   → validate (dedupe, URL check, freshness, geo relevance)
   → extract (verbatim evidence + sentence patterns)
   → simulation inputs (Python arithmetic)
   → finalize (complete | complete_limited)
   ▼
review screen → POST /api/research/{id}/apply
   ▼
Analysis + Documents + scoped Relationships (+ optional pathway run)
```

Each adapter is timeout-bounded and failure-isolated; a failure adds a record to `failures` and a
gap to `missing` without aborting the run. Raw responses are cached in `ResearchCache` with a TTL, so
repeated runs for the same location and query are cheap. Query strings are deduplicated before
retrieval, and papers are deduplicated by DOI or normalized title. In disabled mode the endpoint
returns a `complete_limited` record with no external calls. The optional provider refinement is one
bounded call whose proposals must quote retrieved text verbatim.

## 6. Scenario engine

Each alternative is a table of six triangular parameter ranges. Correlated mode maps Gaussian
copula draws through each triangular quantile function; the declared pair matrix is projected to
the nearest positive-definite correlation matrix before Cholesky decomposition. Independent mode
samples each input separately. Both are seeded and expose realised Spearman correlations.
Indicator formulas are linear/clipped functions documented in `provenance.indicator_formulas`.
Outputs are medians and p05–p95 bands. Sensitivity uses Spearman rank correlation with a normalized
composite of the six indicators.

Counterfactual runs evaluate no-intervention rows (current and stress climate), the proposed
design and selected alternatives under the same inputs, and persist the frame in `ComparisonRun`
with `mode: counterfactual`.

When an assessment is linked to a research run, `simulate_scenario` substitutes the run's suggested
rainfall factor only if the request kept the default `1.0`. The effective factor, clamped to 0.5–1.5,
is written into provenance together with `research_run_id`; explicit request values always win.

## 7. Retrieval

Chunks are embedded at ingestion. Query time computes cosine similarity over all stored vectors plus
token overlap (72/28 weighting). This is O(n) in chunks and appropriate for the demo scale; FAISS or
pgvector is the documented production upgrade path. Local mode returns quotations only; provider
mode requires at least one citation identifier or falls back.

## 8. Extension points

- New intervention categories: add a rule to `INTERVENTION_RULES`, a node to `demo_nodes.json`, and
  variable/population maps.
- New graph edges: add JSON records with provenance and `is_inferred`; reseed with `force=True`.
- PostgreSQL: set `PARADOX_DATABASE_URL`; schema is dialect-neutral (only SQLite PRAGMA is guarded).
- Neo4j / FAISS / pgvector: swap the adjacency and retrieval services without touching routers.
- LLM: set the three provider variables; all outputs are schema-validated and excerpts must match.

## 9. Deployment

The root `Dockerfile` builds the frontend in Node, copies `dist` beside the backend, installs Python
dependencies, and runs uvicorn as a non-root user. Base images are pinned (`node:22.12.0-alpine3.21`,
`python:3.12.8-slim`). SQLite data lives in `/data`, mounted as a named volume. The health endpoint
executes `SELECT 1`. See `docker-compose.yml` and `.github/workflows/ci.yml`. For a clean,
reproducible workspace use `python scripts/seed_workspace.py --reset --benchmark`.

Authentication is optional and environment-gated: `PARADOX_AUTH_ENABLED`, `PARADOX_AUTH_USERS`
(JSON), `PARADOX_SESSION_SECRET`. Sessions are HMAC-signed HttpOnly cookies checked by middleware
on every `/api/*` request; role requirements are derived from the HTTP method.

## 10. Known architectural limits

- SQLite serializes writes; heavy concurrent ingestion should move to PostgreSQL.
- Retrieval scans every chunk; no ANN index yet.
- Graph layout is a custom canvas force simulation, not React Flow.
- No background job queue. Upload extraction is bounded and runs in the thread pool; research runs
  use FastAPI `BackgroundTasks` and live in one process, so multi-worker deployments would need a
  shared queue.
- Authentication is optional and environment-gated; when disabled the app is a single-user research
  prototype, not a multi-tenant service.
