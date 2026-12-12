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
  "name": "ADAPT-X",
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
  "disclaimer": "ADAPT-X produces evidence-linked hypotheses for expert review. ..."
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

Provider work per upload is bounded: at most `PARADOX_LLM_EXTRACTION_CHUNKS` chunks (default 8)
are sent and the pass stops at `PARADOX_LLM_EXTRACTION_BUDGET_SECONDS` (default 60). Chunks that
were not attempted are counted in `relationship_extraction.llm_skipped_chunks` inside
`document_metadata`; re-run extraction on those chunks separately if full coverage is needed. The
route executes in the server's thread pool, so other API requests stay responsive during a slow
provider call.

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
| POST | `/api/analyses/extract` | Parse free-text intervention description into a structured draft. Body: `{"intervention_text": "...", "location": "...", "time_horizon_years": 10, "objectives": ["..."], "intervention_type": null}`. |
| POST | `/api/analyses` | Persist a draft analysis. Returns 201. |
| PATCH | `/api/analyses/{id}` | Update an analysis. `intervention_type` is a manual override and is never silently replaced; an unsupported value returns 422. Changing category or description clears stale pathways. `classification_confirmed: true` confirms a flagged classification. |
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

Draft and analysis responses also carry `classification_confidence`,
`classification_requires_review`, `classification_ambiguity_flags` and `supporting_activities`.
Classification is by primary objective; supporting activities are retained but do not determine
the category. When review is required and unconfirmed, `POST /api/analyses/{id}/run` returns zero
pathways with status `needs_review`. Confirm or correct the category with `PATCH /api/analyses/{id}`
before running pathway discovery or simulation. `intervention_type: "unclassified"` is accepted as
an explicit state and blocks simulation with `409`.

### Pathway discovery diagnostics

`AnalysisOut.pathway_diagnostics` is populated on every `POST /api/analyses/{id}/run` and stays
readable through `GET /api/analyses/{id}`. It records what the bounded traversal actually saw, so a
zero-pathway result can be explained without inventing edges:

```json
{
  "generated_at": "2026-12-12T15:34:18+00:00",
  "intervention_type": "land_restoration",
  "classification": {
    "compatible_category_terms": ["land_restoration", "soil_remediation", "..."],
    "relevant_start_nodes_count": 4,
    "selected_start_node_id": "int_land_restoration"
  },
  "starting_node": {"id": "int_land_restoration", "label": "Land restoration", "node_type": "intervention"},
  "graph": {
    "nodes_total": 265,
    "relationships_total": 200,
    "causal_relationships_retained": 187,
    "filtered_relationships": {"context_relation_type": 8, "non_causal_relation_type": 5}
  },
  "graph_related_nodes": {"count": 54, "sample": []},
  "intervention_decomposition": {
    "catalog_version": 1,
    "original_intervention": {"node_id": "int_land_restoration", "label": "Land restoration", "node_type": "intervention"},
    "matching_summary": {
      "established_mechanism": 5,
      "inferred_requires_verification": 1,
      "hypothesis_requires_research": 2,
      "mechanisms_total": 8,
      "mechanisms_with_matched_nodes": 6,
      "matched_nodes_total": 11
    },
    "mechanisms": [
      {
        "id": "excavation_and_safe_disposal",
        "label": "Excavation and safe disposal",
        "activation": "category_baseline",
        "provenance_class": "inferred_requires_verification",
        "mapping_confidence": 0.55,
        "interpretation_only": true,
        "matched_nodes": [
          {
            "node_id": "mech_spoil_disposal",
            "match_method": "curated_graph_node",
            "match_score": 1.0,
            "total_outgoing_edges": 2,
            "supported_outgoing_edges": 2,
            "rejected_outgoing_edges": [],
            "rejected_relationship_details": [],
            "paths_enumerated": 2,
            "geo_applicability": {"node_geo_scope": "global", "assessment_location": "Parsa–Bara, Nepal", "relevance": "global"}
          }
        ],
        "rejected_matches": [],
        "missing_evidence": ["Site-specific spoil management plan..."],
        "unresolved_links": []
      }
    ],
    "notes": ["Mechanism mappings are interpretations of project activities, not causal relationships..."]
  },
  "traversal": {
    "starting_node_outgoing_relationships": 0,
    "start_nodes_considered": 15,
    "start_nodes_with_outgoing_relationships": 4,
    "starts": [
      {"start_node_id": "int_land_restoration", "kind": "original_intervention", "outgoing_relationships": 0},
      {"start_node_id": "mech_spoil_disposal", "kind": "mapped_mechanism", "mechanism_id": "excavation_and_safe_disposal", "outgoing_relationships": 2}
    ],
    "candidate_relationships_examined": 18,
    "evidence_supported_relationships": 14,
    "inferred_relationships": 4,
    "rejected_relationships": 3,
    "rejection_reasons": {"target already visited (cycle guard)": 2},
    "paths_enumerated": 3,
    "adverse_outcome_nodes_total": 36,
    "terminal_stop_reasons": {},
    "parameters": {"min_hops": 2, "max_hops": 5, "max_candidate_paths": 40,
                   "minimum_edge_confidence": 0.35}
  },
  "outcome": {
    "pathways_created": 3,
    "mechanism_mapping_summary": {"established_mechanism": 5, "inferred_requires_verification": 1,
                                  "hypothesis_requires_research": 2, "mechanisms_total": 8,
                                  "mechanisms_with_matched_nodes": 6, "matched_nodes_total": 11},
    "mechanism_mapping_note": "Intervention-to-mechanism mappings are labelled interpretations and are never stored as causal edges...",
    "why_no_pathway": null,
    "evidence_coverage_note": "Evidence coverage is computed from generated pathways...",
    "research_needs": []
  },
  "scenario_runs_note": "Scenario runs are stored only after a user runs one; zero scenario runs is not a pathway-discovery failure."
}
```

`why_no_pathway.code` is one of `classification_unconfirmed`, `no_supported_start_node`,
`start_node_missing_from_graph`, `no_mapped_mechanism_nodes`,
`no_outgoing_causal_relationships_from_mapped_mechanisms`, `no_reachable_causal_relationships`,
`all_candidate_relationships_rejected`, `no_adverse_path_reached`,
`all_candidate_paths_deduplicated`, `no_pathway_after_scoring`. The legacy
`no_outgoing_causal_relationships_from_start` code is retained for stored older runs.
`outcome.research_needs` lists the specific source-backed evidence required before a missing
first hop may be curated, including per-mechanism needs when decomposition produced no usable
entry point. Diagnostics never change which paths are returned and never raise evidence coverage.

Pathway discovery traverses from the original intervention node **and** from every matched
mechanism node. The mapping into a mechanism node is virtual: it is recorded as an interpretation
in `pathway.explanation.entry_mapping`, is not a `Relationship` row, and never contributes
evidence quality. A pathway whose entry mapping is `inferred_requires_verification` or
`hypothesis_requires_research` is capped at `hypothesis_requiring_verification` even when the
downstream edges are fully documented.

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

## Live evidence research

| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/research` | Start a research run. Returns 202 with the run record. `?wait=true` executes synchronously for scripting and tests. |
| GET | `/api/research/{id}` | Poll run status, stages, sources, evidence, relationships, climate and failures. |
| GET | `/api/analyses/{id}/research` | Research run linked to an existing assessment. |
| POST | `/api/research/{id}/apply` | Create the assessment from a finished run. Body: `{"run_pathways": true, "intervention_type": null, "classification_confirmed": false}`. Returns 201. `intervention_type` is an explicit manual override; unconfirmed or unclassified drafts return 409. |

Start body:

```json
{
  "description": "Reinforce a 24 km river embankment along the Terai floodplain near Biratnagar ...",
  "location": "Biratnagar, Nepal",
  "intervention_type": "flood_protection",
  "time_horizon_years": 20,
  "latitude": null,
  "longitude": null,
  "use_llm": false
}
```

Stages, in order: `understand`, `location`, `climate`, `literature`, `validate`, `extract`,
`simulation`, `finalize`. Each stage carries `status` (`pending`, `running`, `done`, `failed`,
`skipped`) and a human-readable `detail`. Progress in the UI counts finished stages; it is not a
timer. Run `status` is `queued`, `running`, `complete`, `complete_limited` or `failed`. A run is
`complete` only when climate data, at least one literature source and at least two evidence items
were obtained; otherwise it is `complete_limited` and lists `missing` items. `failed` is reserved for
a pipeline exception, which is recorded in `failures`.

The run payload includes `sources` (title, authors, year, venue, DOI, URL, source class, publication
date, retrieval date, geographic relevance, temporal coverage, verification status), `evidence`
(claim, source name and URL, evidence type, retrieval date, temporal coverage, confidence),
`relationships` (subject, target, relation type, evidence class, confidence, verbatim excerpt,
validation status), `climate` (NASA POWER annual precipitation, mean temperature, period, dataset
URL), `simulation_inputs` (suggested rainfall factor, formula, missing variables), `missing`,
`notes`, `failures` and `cache_hits`.

Applying a run creates the analysis with `extraction_mode: "research-grounded"`,
`research_run_id` and the retrieved sources as `Document` rows. Each accepted relationship is stored
with `relationship_metadata.analysis_scope` equal to the new analysis id, so it cannot leak into
other assessments. `apply` returns `analysis_id`, `research_run_id`, `sources_linked`,
`relationships_linked` and `pathways_created`.

When `PARADOX_RESEARCH_ENABLED=false`, `POST /api/research` immediately returns a
`complete_limited` run with every stage `skipped` and no external calls.

## Graph

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/graph` | Filtered nodes and edges. Query: `node_type`, `evidence_class`, `include_inferred` (default true), `min_confidence`, `search`, `analysis_id`. Research-derived edges appear only when `analysis_id` matches their scope. |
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
| POST | `/api/analyses/{id}/counterfactuals` | No-intervention vs proposed vs alternatives under a climate frame. |
| GET | `/api/analyses/{id}/counterfactuals` | Stored counterfactual frames, newest first (max 10). |

Simulate body:

```json
{
  "alternative": "native_restoration",
  "rainfall_factor": 1.0,
  "area_ha": 1000,
  "years": 10,
  "iterations": 4000,
  "seed": 42,
  "parameter_overrides": {},
  "uncertainty_mode": "correlated"
}
```

Response includes `scenario`, `scenario_label`, `indicators` (each with `baseline_median`,
`intervention_median`, `delta_median`, `delta_p05`, `delta_p95`, `unit`, `direction_good`,
`provenance`), `sensitivity` (Spearman rank correlation and importance per parameter),
`parameter_summary`, `correlations` (target and realised Spearman rho per declared pair),
`uncertainty_mode`, `assumptions`, `limitations` and `provenance` containing the parameter
ranges and indicator formulas. Ranges are demo estimates, labelled as such.

If the analysis has a linked research run, its suggested rainfall factor is used **only** when the
request leaves `rainfall_factor` at the default `1.0`. The value is clamped to 0.5–1.5, recorded as
`provenance.effective_rainfall_factor` with `provenance.research_run_id`, and explained in
`assumptions`. An explicit non-default factor from the request always wins.

Compare body adds the same `uncertainty_mode` switch:

```json
{
  "analysis_id": "ana_...",
  "alternatives": ["native_restoration", "monoculture_plantation", "assisted_regeneration"],
  "area_ha": 1000,
  "years": 20,
  "iterations": 600,
  "seed": 42,
  "uncertainty_mode": "correlated"
}
```

Response returns per-alternative `objectives`, `uncertainty`, `is_pareto_efficient`, `caveats`,
plus `pareto_keys` (non-dominated set), `objective_labels` and `trade_off_summary`. No single
"best" alternative is asserted.

Counterfactual body:

```json
{
  "analysis_id": "ana_...",
  "intervention": "native_restoration",
  "alternatives": ["assisted_regeneration"],
  "climate_preset": "wet_extreme",
  "area_ha": 900,
  "years": 20,
  "iterations": 500,
  "seed": 42,
  "uncertainty_mode": "correlated"
}
```

`climate_preset` is `current`, `wet_extreme` (rainfall factor 1.35) or `dry_extreme` (0.70).
Rows carry `kind` (`baseline`, `proposed`, `alternative`), `climate_preset`, `values`,
`uncertainty` (p05/p95 per objective) and `caveats`. Baseline stress offsets apply only to the
no-intervention row and are explicitly labelled demo screening values.

## Independent validation

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/analyses/{id}/validation` | Summary, metrics, reviewer stats, review ledger. |
| GET | `/api/analyses/{id}/validation/export` | Blinded review CSV (`text/csv`). |
| POST | `/api/analyses/{id}/validation/import` | Multipart CSV upload; upserts on `(pathway_id, reviewer)`. |
| POST | `/api/analyses/{id}/validation/reviews` | Add or update one review through JSON. |
| DELETE | `/api/analyses/{id}/validation/reviews/{review_id}` | Remove a review (admin role when auth is on). |

The export omits classification, score and every system recommendation. Import requires
`pathway_id`, `reviewer` and `decision` (`supported`, `rejected`, `uncertain`); `affiliation`,
`confidence` (1–5) and `notes` are optional. The summary reports coverage, system and expert
counts, confusion matrix, precision, recall, F1, false-positive rate, agreement, Cohen's kappa,
Fleiss' kappa and per-reviewer statistics. With no reviews it returns:

```json
{
  "analysis_id": "ana_...",
  "has_reviews": false,
  "metrics": null,
  "reviews": [],
  "empty_state": "No expert reviews have been uploaded ...",
  "methodology_notes": ["..."]
}
```

## Authentication

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/auth/me` | Session state, user, permissions. Always public. |
| POST | `/api/auth/login` | JSON `{username, password}`; sets signed HttpOnly cookie. |
| POST | `/api/auth/logout` | Clears the session cookie. |

Authentication is disabled by default. When `PARADOX_AUTH_ENABLED=true`, protected routes return
`401` without a valid session and `403` when the role is insufficient. `GET`/`HEAD` require
viewer, `POST`/`PATCH`/`PUT` require analyst, `DELETE` requires admin. `/api/health` and
`/api/auth/*` remain public. Cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` when
`PARADOX_COOKIE_SECURE=true` or the environment is production.

## Dashboard

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/dashboard` | Metrics, recent analyses, top pathways, activity feed, Nepal sites, data notice, runtime modes. `mode` includes `extraction`, `llm_model`, `embedding`, `database`, `demo_data`. |

## Errors

Standard FastAPI shape:

```json
{"detail": "Analysis not found."}
```

Codes used: `400` invalid upload, `404` missing entity, `409` research run not finished, an
unconfirmed/unclassified intervention category, or an unsupported simulation family, `422` schema
or unsupported category validation, `500` unexpected. The frontend surfaces `detail` in an alert
banner.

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
