# Methodology

This document specifies how ADAPT-X produces, scores, and classifies unknown pathway
candidate. It separates what the system computes from what it merely ranks, and it states
where demo data is synthetic.

## 1. The research question

ADAPT-X addresses: *given an environmental intervention, which adverse consequences could
arise through indirect causal chains that the literature has not yet connected?*

The output is a set of **hypotheses**, not discoveries. A pathway is a mechanically
plausible chain of documented relationships with an explicit evidence status. The system is
designed to make the chain auditable, not to prove it true.

## 2. Evidence model

Every graph edge carries:

| Field | Meaning |
| --- | --- |
| `relation_type` | One of `causes`, `contributes_to`, `enables`, `amplifies`, `mitigates`, `inhibits`, `correlates_with`, `part_of`, `located_in`, `affects` |
| `confidence` | Curator-assigned 0–1 support strength, not a probability |
| `polarity` | `+1` or `-1`, direction of effect on the target |
| `is_inferred` | `true` when the edge was not stated verbatim in a source document |
| `document_id` / `chunk_id` / `excerpt` | Provenance for direct edges |
| `conditions` | Scope qualifiers under which the relation holds |
| `contradicting_evidence` | Free text describing known counter-evidence |

Two evidence classes matter for scoring:

- **Direct**: extracted from or curated against a named source with an excerpt.
- **Inferred**: a mechanistic or definitional bridge introduced by the curator. These are
  flagged in the database and surfaced in every pathway that uses them.

**Rule:** an inferred edge can never be silently promoted to direct. The pathway UI shows a
count of inferred hops and a separate "unsupported links" list.

### 2a. Intervention decomposition and entry mapping

A broad category node such as `Land restoration` often has no curated first hop, while the
project's actual activities do. The decomposer reads a curated catalog
(`backend/app/data/intervention_mechanisms.json`) and splits the selected category into its
mechanisms and activities. Category mechanisms marked `baseline` are always active; others are
activated when the intervention text, intended benefits or assumptions mention their keywords.
Activities from compatible categories (for example soil remediation inside a land-restoration
project) are added only when the text supports them.

Each active mechanism is matched to existing graph nodes in three steps, in order:

1. **Curated node id** from the catalog — score 1.0.
2. **Explicit alias** against node labels and node aliases — score 1.0 exact, 0.85 partial.
3. **Semantic fallback** by content-token overlap — accepted at 0.60, top three matches only.

A match carries one provenance class. The classes are not interchangeable:

| Class | Meaning |
| --- | --- |
| `direct_source` | The mapping itself is stated by a retrieved source |
| `established_mechanism` | The activity is an established representation of the mapped node |
| `inferred_requires_verification` | The activity-to-node linkage is plausible but site-specific |
| `hypothesis_requires_research` | No adequate node or evidence exists; the link is a research question |

Mappings are **interpretations**, stored in `extraction_payload.intervention_mechanisms` and in
diagnostics. They never create a `Relationship`, never alter edge evidence, and never raise
evidence coverage. A mechanism with no acceptable node reports its missing evidence and
unresolved aliases instead of being forced onto the nearest generic variable.

Pathway enumeration may start from the original intervention node and from every matched
mechanism node, except activities marked `neutral` (assessment, sampling, monitoring). Those are
reported in diagnostics with `entry_excluded_reason` because observing a state is not a causal
first hop. The jump into a mechanism node is a **virtual bridge**: it carries the
mechanism's action polarity for sign propagation, and its provenance is written to
`pathway.explanation.entry_mapping`. Because the bridge is not a sourced edge, a pathway that
enters through `inferred_requires_verification` or `hypothesis_requires_research` cannot be
classified above `hypothesis_requiring_verification`, no matter how well documented the
downstream chain is.

## 3. Pathway enumeration

Input: an intervention node `I` plus zero or more matched mechanism entry nodes `M`. Search
parameters: minimum 2 hops, maximum 5 (default), candidate cap 40.

Algorithm:

1. Build a causal adjacency list from edges whose relation type is in
   `{increases, decreases, influences, transfers_risk_to, delays, transforms}` and whose
   confidence is at least 0.35. Context relations
   `{affects, located_in, correlates_with, supports, depends_on}` are excluded, as are
   research-derived edges scoped to a different assessment.
2. Exclude waypoint nodes of type `location`, `population`, `sector`, or `ecosystem` so that
   geographic or categorical nodes cannot be mistaken for causal steps.
3. Depth-first enumerate simple paths (no repeated nodes) from `I` and from each `m ∈ M` of
   length 2–5.
4. Keep a path only if the terminal node is an `outcome` node marked `is_adverse` and the
   product of edge polarities is positive (net adverse).
5. Sort, cap at 40, deduplicate by node sequence, and retain alternate mechanism entries for the
   same node sequence as provenance metadata.

This is deliberately **bounded and non-exhaustive**. Larger graphs will miss deep chains; the
cap is a compute-safety and reviewability choice. The API reports whether the cap was hit.

### 3a. Why a run produced zero pathways

Every run persists `pathway_diagnostics` in `Analysis.extraction_payload` and exposes it as
`AnalysisOut.pathway_diagnostics`. The traversal is instrumented, not altered: it records the
graph inventory, relationship types filtered out, relevant start nodes for the classification,
the original intervention node, the decomposition and every mechanism-to-node match, per-start
traversal counts, related graph nodes (connected or not), every relationship examined, which
relationships were traversed, per-edge rejection details and aggregate reason counts, terminal stop
reasons and the duplicate count.
When no pathway is created the diagnostics name a cause: unconfirmed classification, missing
start node, no mechanism matched a graph node, no outgoing causal edges from the original or any
mapped mechanism node, no reachable edges, all candidates rejected, no adverse terminal reached,
all paths duplicated, or no survivor after scoring. A zero result also carries explicit
`research_needs` describing the evidence required before a missing edge may be curated, including
per-mechanism missing evidence and disconnected mapped nodes. Diagnostics never invent edges,
citations or confidence, and zero pathways leave evidence coverage at 0% by definition rather
than implying an empty source library. Zero scenario runs are a separate user-triggered state and
are labelled as such.

## 4. Scoring

Each pathway receives seven explanatory factors, each normalized to 0–1:

| Factor | Definition |
| --- | --- |
| `evidence_quality` | Mean per-hop evidence-class weight (direct > mechanism inference > definitional bridge) |
| `relationship_confidence` | Mean curator confidence across hops |
| `mechanistic_plausibility` | Mean relation-strength weight across hops |
| `spatial_compatibility` | 0.65 × mean + 0.35 × minimum scope compatibility, judged against the analysis location |
| `temporal_compatibility` | 0.65 × mean + 0.35 × minimum time-lag compatibility with the stated horizon |
| `contradiction_adjustment` | Starts at 1.0; −0.11 per contradiction, −0.10 per severe contradiction, floor 0.32 |
| `unsupported_edge_penalty` | 1.0 − 0.18 per inferred/uncited hop, floor 0.40 |

The score is multiplicative:

```
score = 100 × evidence_quality × relationship_confidence × mechanistic_plausibility
      × spatial_compatibility × temporal_compatibility
      × contradiction_adjustment × unsupported_edge_penalty
```

Reported on a 0–100 scale. **This is a ranking index, not a probability.** A score of 29.7
means "ranks above a 24.1 in this workspace," nothing more. The API sets
`score_is_not_probability: true` and includes the formula in every pathway explanation. The
UI states this next to every score.

## 4b. Intervention classification

The intervention category is chosen from the **primary objective** of the full description,
intended benefits, scale, location and stated objectives — not from isolated keywords. Each
category has weighted primary patterns and low-weight supporting patterns. A supporting activity
(for example drainage improvement or wastewater management inside a land-remediation project) is
recorded in `supporting_activities` and cannot on its own become the category. Urban drainage is
context-gated: it requires an urban or stormwater frame, so drainage mentioned at a polluted
industrial site does not silently reclassify the project.

Categories: land restoration, soil remediation, industrial pollution remediation, ecological
restoration, wastewater treatment, forest restoration/afforestation, wetland restoration, flood
protection, urban drainage, urban cooling, road development, hydropower, agricultural adaptation,
solar energy. `unclassified` is a valid explicit state.

Every extraction returns:

- `classification_confidence` (0–1), `classification_basis` and `classification_alternatives`;
- `classification_requires_review` when confidence is low or competing primary objectives are
  incompatible;
- `classification_manual_override` when a user-selected category differs from the text result.

A user-selected category is authoritative and is never silently replaced. An unsupported explicit
category is rejected (`422`) rather than mapped to another project. The original description is
stored unchanged. While a classification requires review and is unconfirmed, pathway discovery
returns status `needs_review` with zero pathways, and scenario/alternative endpoints return `409`;
this prevents unrelated causal chains from being attached to a possibly wrong category. Changing
the category or description clears stale pathways.

Simulation families group the categories. Land, soil, industrial-pollution and ecological
restoration share the `restoration` family; wastewater treatment has its own `wastewater` family.
An `unclassified` assessment has no simulation family and is blocked explicitly rather than
falling back to forest parameters.

## 5. Classification

Six labels, assigned by explicit branch rules so the reason is inspectable:

| Label | Rule (abbreviated) |
| --- | --- |
| `contradicted_by_evidence` | Any severe contradiction (a note or excerpt containing "reversed", "not generalizable", "contradict", "refute") |
| `directly_supported` | Single documented hop with evidence_quality ≥ 0.75, confidence ≥ 0.75, no unsupported links |
| `insufficient_evidence` | Fewer than 2 hops and not directly supported, OR evidence_quality < 0.45, OR confidence < 0.45, OR ≥ 60% of hops unsupported |
| `hypothesis_requiring_verification` | At least one inferred or uncited hop, below the 60% threshold |
| `partially_supported` | All hops documented, but spatial compatibility < 0.55, temporal < 0.55, or contradiction_adjustment < 0.72 |
| `indirectly_supported` | All hops documented and no explicit contradiction — still an indirect inference, not a whole-pathway observation |

Classification is **factor-explained**: the API returns `classification_reason` alongside the
label so a reviewer can see why. No label is a claim of truth.

## 6. Corrigibility and review

Every pathway has a review workflow: `pending → confirmed | rejected | needs_more_evidence`,
with a reviewer note and an append-only `Activity` record. Confirmations are workspace-local
judgments, not external endorsements. The benchmark (see `EVALUATION.md`) measures how well
the classifier separates curated positive from negative cases.

## 7. Scenario simulation

Each alternative is a table of six triangular parameter estimates: carbon accrual rate
(tC/ha/yr), dry-season streamflow change (%), flood peak reduction (%), soil retention
improvement (%), biodiversity index change (points), and relative implementation cost index.
Each Monte Carlo draw samples all six inputs, computes indicator formulas (documented in
`provenance.indicator_formulas`), and returns baseline/intervention medians plus p05–p95 bands
for each delta.

**Correlated uncertainty.** The default mode samples through a Gaussian copula: latent
multivariate-normal draws are mapped through the standard normal CDF to uniforms, then through
each triangular quantile function. Category-specific demo pairs declare the expected direction
and rough strength of dependence (for example carbon accrual with soil retention at ρ = 0.50).
The target matrix is projected onto the nearest positive-definite correlation matrix by
eigenvalue clipping before Cholesky decomposition, so every draw is valid. The response reports
each pair's `target_rho` and the `realized_rho` computed on the seeded draws (Spearman). The
`independent` mode samples each input separately and reports the same realised correlations,
which should sit near zero; it exists for comparison, not as a claim that independence is true.
The dependence values are demo elicitations, not fitted local correlations.

Sensitivity is Spearman rank correlation between each parameter and a normalized composite
of the six indicators. Reported values are **conditional on the entered ranges**. Demo ranges
are explicitly labelled estimates, not site calibration. `rainfall_factor`, `area_ha` and
`parameter_overrides` adjust the scenario; overrides replace the named triplet.

Pareto comparison evaluates five objectives (adverse risk, cost, implementation difficulty,
equity impact, time to effect) by pairwise dominance. Non-dominated alternatives are returned
as the frontier; the API never asserts a single "best" option.

## 7a. Counterfactual frames

`POST /api/analyses/{id}/counterfactuals` evaluates four kinds of row on shared inputs:

1. **No intervention, current climate** — all objectives at zero change; a reference row.
2. **No intervention, stress climate** — a screening-level offset table per category, applied
   only to the baseline. It is a demo framing device, not a downscaled projection.
3. **Proposed design** under current climate and, when a stress frame is selected, again under
   that frame (rainfall factor 1.35 wet, 0.70 dry).
4. **Selected alternatives** under the same two climate conditions.

All simulated rows share area, horizon, seed and uncertainty mode, so differences are
attributable to the design. The response stores `baseline_note`, per-row caveats and the full
frame in `comparison_runs` for history.

## 7b. Geographic transferability

Evidence observed outside Nepal is not treated as automatically applicable. Every relationship
carries a `geo_scope` string classified into one of five classes with a fixed transfer weight:
Nepal 1.00, South Asia / Hindu Kush Himalaya 0.85, global 0.70, other region 0.45, unstated
0.50. The weight enters the spatial-compatibility factor before pathway scoring. Each pathway
returns a `geo_summary` with class counts, local/regional/foreign shares, the mean transfer
weight, the analysis-adjusted spatial score and a descriptive label (`Nepal-anchored`,
`Foreign evidence dominated`, `Mixed geography`, and so on). The weights are transparent
conventions, not meta-analytically estimated transfer coefficients.

## 7c. Live evidence research

Before an assessment is created, an optional research run gathers evidence for the specific
intervention and location. It is deterministic-first and free-source-only.

**Sources.** OpenStreetMap Nominatim for geocoding, NASA POWER monthly reanalysis (`PRECTOTCORR`,
`T2M`, 10 complete years) for climate, and OpenAlex for literature with a Crossref fallback when
OpenAlex returns nothing. Requests carry a descriptive user agent and bounded timeouts; raw
responses are cached in SQLite for `PARADOX_RESEARCH_CACHE_TTL_HOURS` with cache hits counted.

**Pipeline.** `understand` (deterministic intervention draft) → `location` (requester coordinates
or geocoding) → `climate` → `literature` (category/benefit/location queries, deduplicated, bounded
paper count, per-query OpenAlex then Crossref fallback) → `validate` (DOI/title dedupe, HTTP(S)-only
URLs, stale-source notes, geographic relevance check) → `extract` (evidence statements from
retrieved abstracts and climate values) → `simulation` (Python arithmetic) → `finalize`.

When a provider is configured and `use_llm` is true, one bounded call may propose up to two extra
literature search strings. Query strings are not evidence: the provider cannot add sources,
findings or citations, and any returned records still pass through normal retrieval, dedupe and
provenance recording.

**Evidence statements** are retained verbatim from retrieved abstracts or constructed from retrieved
climate values. Each carries source name and URL, publication date when known, retrieval date,
source class, evidence type (`observed_quantitative`, `projected_quantitative`, `observational`,
`association`, `reanalysis_climatology`, `model_derived`), geographic relevance, temporal coverage,
verification status (`retrieved_not_independently_verified`) and confidence (left null when the
source states none). Publication year is never treated as the observation period, and reanalysis is
never described as a live measurement.

**Relationships** are extracted with the same deterministic sentence patterns used for documents.
Each relationship keeps the verbatim excerpt and is marked
`evidence_supported_pending_review`. An optional single provider call may propose relationships, but
a proposal is discarded unless its excerpt is found verbatim in retrieved material; provider output
is schema-checked, and every accepted proposal still requires expert review.

**Conflicts and gaps.** Opposite directions of change for the same variable produce a contested
note. Sources older than 15 years are retained only as mechanism evidence and flagged. Missing
coordinates, climatology or literature are listed explicitly; runs with insufficient evidence are
labelled `complete_limited`, never completed by invention.

**Simulation link.** The run suggests a rainfall factor
`clamp(annual_precipitation_mm / 1200, 0.5, 1.5)`, a transparent heuristic rather than a calibrated
hydrological estimate. It is applied only when the scenario request leaves `rainfall_factor` at its
default `1.0`; the effective value is written to provenance and explained in assumptions.

**Graph scoping.** Applied research relationships are stored with
`relationship_metadata.analysis_scope = analysis_id`. Pathway discovery and the graph API only admit
those edges for the matching assessment, so retrieved evidence cannot silently alter other cases.

## 8. Independent validation

The validation workflow separates the system's judgement from the reviewer's:

1. `GET /api/analyses/{id}/validation/export` produces a blinded CSV containing only
   `pathway_id`, the claim, the outcome node and blank reviewer columns. Classification, score
   and any recommendation are withheld.
2. Reviewers mark each pathway `supported`, `rejected` or `uncertain`, with confidence 1–5 and
   notes.
3. `POST /api/analyses/{id}/validation/import` accepts the completed CSV and upserts on
   `(pathway_id, reviewer)`, so a reviewer can revise a judgement without creating duplicates.
4. The summary computes a majority consensus per pathway. A system call is **positive** when its
   classification is directly, indirectly or partially supported. Consensus `uncertain` rows are
   reported separately and excluded from the binary confusion matrix.
5. Precision, recall, F1 and false-positive rate compare system positives with consensus
   positives. Cohen's kappa measures system-versus-consensus agreement; a generalised Fleiss'
   kappa measures agreement among reviewers across the three decisions. Per-reviewer counts and
   agreement are returned.
6. With no imported reviews the summary returns `has_reviews: false`, no metrics and an explicit
   empty state. No reviewers, decisions or scores are seeded.

Results describe the uploaded sample only. A high kappa does not establish that the underlying
science is correct; it measures agreement with the reviewers who happened to participate.

## 9. Retrieval and answer grounding

Local mode embeds chunks with a deterministic hashing embedder and retrieves by cosine
similarity plus token overlap. Answers quote retrieved excerpts only. Provider mode passes
retrieved context to a configured OpenAI-compatible model and requires at least one citation
identifier in the response; otherwise it falls back to extractive mode. All provider output
is schema-validated, and any quoted excerpt must match the retrieved text.

## 10. What is synthetic

- Documents in the demo workspace are **real bibliographic records and abstracts** from
  OpenAlex/Crossref, but several lack abstracts and are metadata-only.
- The 24 uncited edges are curator-inferred bridges, labelled as such.
- Demo simulation parameter ranges are illustrative, not measured for any site.
- Pathway scores rank internal candidates; they are not external validity claims.

## 11. Known methodological limits

- Co-occurrence gap detection is a screening heuristic, not evidence of a missing mechanism.
- Path enumeration is bounded; absence of a pathway is not evidence of its impossibility.
- Confidence values are curator estimates unless extracted from a stated effect size.
- Single-reviewer demo workspace; the validation workflow is implemented, but no external
  reviewers have completed the blinded sheet, so no precision, recall or kappa values are shown.
- Dependence pairs and climate baseline offsets are transparent demo conventions, not fitted or
  downscaled values.
- Geographic transfer weights are fixed conventions; they are not estimated from a transfer
  model or validated empirically.
- Live research retrieval depends on third-party free APIs; coverage, relevance ranking and
  abstract availability vary by query and can change over time. Retrieval is not independent
  replication, and the geographic-relevance check is metadata-based, not a spatial analysis.
- The rainfall-factor heuristic is a transparent convention, not a calibrated hydrological
  relationship; it exists to connect retrieved climatology to the scenario engine without
  pretending to downscale it.
- LLM extraction path is wired but unverified without a configured provider.
