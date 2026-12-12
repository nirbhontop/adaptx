# Architecture

## 1. System shape

PARADOX is a single-deployable research workspace:

```
React + TypeScript + Vite + Tailwind
                │  /api
                ▼
        FastAPI application
   ┌────────────┼─────────────────────┐
   │            │                     │
 routers     services              SQLAlchemy
 (6)         (10)                  SQLite / PostgreSQL
```

The backend serves the built frontend when `frontend/dist` exists, so production is one process
plus one database. In development, Vite proxies `/api` to port 8000.

## 1a. Frontend surfaces

- `/` — public editorial site (consequence receipt, honesty contract, instruments, Nepal sites,
  quickstart, provider check).
- `/dashboard` — workbench shell: overview, analyses, analysis detail, evidence library, graph
  explorer, grounded assistant, methods.
- Both surfaces share `src/index.css` tokens. Field mode is the light default; Lab mode is toggled
  by `html.dark`. The choice persists in `localStorage["paradox-theme"]`. Workbench legacy utility
  names are remapped to the same tokens so panels, tables and the canvas follow the active mode.

## 2. Backend modules

| Module | Responsibility |
| --- | --- |
| `api/documents.py` | Evidence listing, detail, upload ingestion, deletion |
| `api/graph.py` | Filtered graph, node neighbourhood, co-occurrence gaps |
| `api/analyses.py` | Draft extraction, CRUD, pathway run, review workflow |
| `api/rag.py` | Grounded retrieval endpoint |
| `api/simulations.py` | Monte Carlo scenario + Pareto comparison |
| `api/dashboard.py` | Aggregated metrics, recent items, activity, Nepal sites |
| `services/ingestion.py` | PDF/TXT/MD/CSV extraction, chunking, embedding, provenance |
| `services/extraction.py` | Rule extraction; optional provider extraction with excerpt verification |
| `services/embeddings.py` | Deterministic hash embedder; optional Sentence Transformers |
| `services/retrieval.py` | Hybrid vector + token retrieval; extractive or provider answer |
| `services/llm.py` | OpenAI-compatible client, timeouts, JSON validation |
| `services/upd.py` | Bounded path enumeration, scoring, classification |
| `services/simulation.py` | Triangular-draw Monte Carlo engine |
| `services/optimization.py` | Five-objective Pareto dominance |
| `services/seed.py` | Idempotent demo workspace seeding |
| `services/seed.py` runs three Nepal analyses through UPD on first startup |

## 3. Data model

```
Document 1──n Chunk
Document 1──n Relationship
Node n──n Relationship (source/target)
Analysis 1──n Pathway
Analysis 1──n ScenarioRun
Analysis 1──n ComparisonRun
Activity (append-only log)
```

Key integrity choices:

- `Chunk.embedding` is `LargeBinary` holding normalized float32 vectors.
- Every relationship may carry `document_id`, `chunk_id`, `page_ref`, `excerpt`, `conditions`,
  `geo_scope`, `temporal_scope`, `time_lag_years`, `contradicting_evidence`.
- `is_inferred` is a first-class boolean, not a UI annotation.
- `ReviewStatus` is stored per pathway, with reviewer note and activity event.

## 4. Graph construction path

1. `ingest_demo_document` creates a metadata/abstract record and one embedded chunk.
2. `demo_nodes.json` loads typed nodes.
3. `demo_relationships.json` loads 79 edges; `document_key` maps to `Document.id`, with 24 edges
   intentionally carrying no document (mechanistic bridges or definitional links).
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

## 6. Scenario engine

Each alternative is a table of six triangular parameter ranges. Draws are independent and seeded.
Indicator formulas are linear/clipped functions documented in `provenance.indicator_formulas`.
Outputs are medians and p05–p95 bands. Sensitivity uses Spearman rank correlation with a normalized
composite of the six indicators.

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
dependencies, and runs uvicorn. SQLite data lives in `/data`, mounted as a named volume. The health
endpoint executes `SELECT 1`. See `docker-compose.yml`.

## 10. Known architectural limits

- SQLite serializes writes; heavy concurrent ingestion should move to PostgreSQL.
- Retrieval scans every chunk; no ANN index yet.
- Graph layout is a custom canvas force simulation, not React Flow.
- No background job queue; expensive operations are bounded and synchronous.
- No authentication/authorization layer; this is a research prototype, not a multi-tenant service.
