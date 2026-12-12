# API Reference

Base URL: `http://127.0.0.1:8000`. Interactive schema: `/docs` (Swagger) and `/redoc`.
All responses are JSON. IDs are opaque strings. The API is synchronous and unauthenticated
by design (single-user research prototype).

## System

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/health` | Liveness plus database check. Returns `status: ok` or `degraded`. |
| GET | `/api/system/status` | Runtime configuration, row counts, disclaimer text. |
| GET | `/api/system/modes` | Extraction/embedding mode, LLM configured flag, UPD bounds. |

Example `/api/system/status`:

```json
{
  "name": "PARADOX",
  "version": "1.0.0",
  "environment": "development",
  "llm_mode": "local",
  "llm_model": null,
  "embedding_mode": "hash",
  "embedding_model": "hash-384",
  "database": "sqlite",
  "demo_data_enabled": true,
  "document_count": 31,
  "relationship_count": 79,
  "pathway_count": 14,
  "inferred_edge_count": 15,
  "disclaimer": "PARADOX produces evidence-linked hypotheses for expert review. ..."
}
```

## Documents (evidence library)

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/documents` | List documents. Query: `search`, `source_type`, `demo_only`. |
| GET | `/api/documents/{id}` | Document detail with chunks and extracted relationships. |
| POST | `/api/documents/ingest` | Multipart upload. Fields: `file` (required), `title`, `authors` (comma-separated), `year`, `venue`, `doi`, `abstract`, `use_llm` (bool, default `true`). Returns 201. |
| DELETE | `/api/documents/{id}` | Remove document; relationships keep history with `source_document_removed: true`. Returns 204. |

Supported upload types: `.pdf`, `.txt`, `.md`, `.csv`. Uploads are chunked, embedded, and
conservatively mined for candidate relationships. Extracted edges always carry the source
sentence and page. When an OpenAI-compatible provider is configured and `use_llm` is true, the
provider proposes relationships against the chunk text; excerpts are verified against the source
before storage. If the provider fails, ingestion falls back to the deterministic rule extractor.
`DocumentSummary.extraction_mode` reports `llm-provider`, `deterministic-local` or `curated-demo`,
and `extraction_model` names the model when one was used.

List response:

```json
{
  "total": 31,
  "items": [
    {
      "id": "doc_...",
      "title": "...",
      "authors": ["..."],
      "year": 2021,
      "venue": "...",
      "doi": "10.xxxx/...",
      "source_type": "journal_article",
      "is_demo": true,
      "ingestion_status": "ready",
      "relationship_count": 4,
      "chunk_count": 1,
      "abstract_excerpt": "...",
      "extraction_mode": "deterministic-local",
      "extraction_model": null
    }
  ]
}
```

## Analyses and pathways

| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/analyses/extract` | Parse free-text intervention description into a structured draft. Body: `{"intervention_text": "...", "location": "...", "time_horizon_years": 10, "objectives": ["..."]}`. |
| POST | `/api/analyses` | Persist a draft analysis. Returns 201. |
| GET | `/api/analyses` | List analyses with pathway counts. |
| GET | `/api/analyses/{id}` | Analysis detail. |
| POST | `/api/analyses/{id}/run` | Run bounded pathway discovery; persists pathways. Returns created count and message. |
| GET | `/api/analyses/{id}/pathways` | Pathways sorted by score descending, each with edges, citations, factor breakdown. |
| PATCH | `/api/analyses/pathways/{pathway_id}/review` | Set `review_status` (`unreviewed`, `under_review`, `expert_validated`, `rejected`) and `reviewer_note`. |

`AnalysisCreate` body:

```json
{
  "title": "Community forest restoration — Kavre",
  "intervention_text": "Restore degraded community forest ...",
  "intervention_type": "forest_restoration",
  "location": "Kavre, Middle Hills",
  "country": "Nepal",
  "intended_benefits": ["slope stabilisation", "dry-season water"],
  "ecosystems": ["mid-hill forest"],
  "environmental_variables": ["soil moisture", "runoff"],
  "affected_populations": ["smallholder farmers"],
  "time_horizon_years": 10,
  "assumptions": ["No major land-use change"],
  "extraction_mode": "local"
}
```

Pathway shape (abridged):

```json
{
  "id": "pw_...",
  "analysis_id": "ana_...",
  "name": "Forest restoration → reduced infiltration? → downstream water stress",
  "node_sequence": [{"id": "...", "label": "...", "node_type": "intervention", "is_adverse": false}],
  "edge_ids": ["rel_...", "rel_..."],
  "hops": 4,
  "score": 29.7,
  "classification": "indirectly_supported",
  "factor_scores": {
    "evidence_quality": 0.62, "relationship_confidence": 0.7,
    "mechanistic_plausibility": 0.68, "spatial_compatibility": 0.58,
    "temporal_compatibility": 0.72, "contradiction_adjustment": 1.0,
    "unsupported_edge_penalty": 0.82, "composite_index": 29.7
  },
  "explanation": {
    "score_is_not_probability": true,
    "scoring_formula": "100 × evidence_quality × ...",
    "unsupported_edge_count": 1,
    "classification_reason": "..."
  },
  "counterevidence": [],
  "unsupported_edges": ["rel_..."],
  "review_status": "unreviewed",
  "reviewer_note": ""
}
```

## Graph

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/graph` | Filtered nodes and edges. Query: `node_type`, `evidence_class`, `include_inferred` (default true), `min_confidence`, `search`. |
| GET | `/api/graph/gaps` | Co-occurrence pairs with no direct edge. Query: `limit` (1–40, default 15). |
| GET | `/api/graph/nodes/{id}` | Node detail with incoming and outgoing relationships. |

Gap response includes a hard notice: co-mention is a retrieval lead, not causal evidence.

## Retrieval (evidence assistant)

| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/rag/query` | Grounded question answering over indexed chunks. |

Body:

```json
{
  "query": "What evidence links forest cover change to dry-season water availability?",
  "top_k": 6,
  "document_ids": null
}
```

Local mode returns quotations from retrieved chunks with document IDs. Provider mode requires a
citation identifier in the model output or falls back to extractive mode. The response includes
`mode`, `answer`, `caveat`, `provider_model` (present when a provider answered), and `citations`
with `chunk_id`, `document_id`, `document_title`, `authors`, `year`, `doi`, `page`, `excerpt`,
`score`.

## Simulation

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/simulations/alternatives` | List intervention profiles, descriptions and caveats. |
| POST | `/api/analyses/{id}/simulate` | Monte Carlo scenario for one alternative. |
| POST | `/api/analyses/{id}/compare` | Pareto comparison across selected alternatives. |

Simulate body:

```json
{
  "alternative": "native_restoration",
  "rainfall_factor": 1.0,
  "area_ha": 1000,
  "years": 10,
  "iterations": 4000,
  "seed": 42,
  "parameter_overrides": {}
}
```

Response includes `scenario`, `scenario_label`, `indicators` (each with `baseline_median`,
`intervention_median`, `delta_median`, `delta_p05`, `delta_p95`, `unit`, `direction_good`,
`provenance`), `sensitivity` (Spearman rank correlation and importance per parameter),
`parameter_summary`, `assumptions`, `limitations` and `provenance` containing the parameter
ranges and indicator formulas. Ranges are demo estimates, labelled as such.

Compare body:

```json
{
  "analysis_id": "ana_...",
  "alternatives": ["native_restoration", "monoculture_plantation", "assisted_regeneration"],
  "area_ha": 1000,
  "years": 20,
  "iterations": 600,
  "seed": 42
}
```

Response returns per-alternative `objectives`, `uncertainty`, `is_pareto_efficient`, `caveats`,
plus `pareto_keys` (non-dominated set), `objective_labels` and `trade_off_summary`. No single
"best" alternative is asserted.

## Dashboard

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/dashboard` | Metrics, recent analyses, top pathways, activity feed, Nepal sites, data notice, runtime modes. `mode` includes `extraction`, `llm_model`, `embedding`, `database`, `demo_data`. |

## Errors

Standard FastAPI shape:

```json
{"detail": "Analysis not found."}
```

Codes used: `400` invalid upload, `404` missing entity, `422` schema validation, `500` unexpected.
The frontend surfaces `detail` in an alert banner.

## Conventions

- All timestamps are UTC ISO-8601 strings.
- `score` is `composite_index * 100`; it is a ranking index, not a probability.
- `is_inferred` edges are always surfaced; clients must not render an inferred hop as
  directly cited.
- Pathway `classification` is one of `directly_supported`, `indirectly_supported`,
  `partially_supported`, `hypothesis_requiring_verification`, `contradicted_by_evidence`,
  `insufficient_evidence`.
- The API never returns fabricated citations: every `document_id`/`doi` corresponds to a stored
  document row, and excerpts are stored verbatim from ingestion or curation.
