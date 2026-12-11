# Methodology

This document specifies how PARADOX produces, scores, and classifies unknown pathway
candidate. It separates what the system computes from what it merely ranks, and it states
where demo data is synthetic.

## 1. The research question

PARADOX addresses: *given an environmental intervention, which adverse consequences could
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

## 3. Pathway enumeration

Input: an intervention node `I`. Search parameters: minimum 2 hops, maximum 5 (default),
candidate cap 40.

Algorithm:

1. Build a causal adjacency list from edges whose relation type is in
   `{causes, contributes_to, enables, amplifies, mitigates, inhibits}` and whose confidence
   is at least 0.35.
2. Exclude waypoint nodes of type `location`, `population`, `sector`, or `ecosystem` so that
   geographic or categorical nodes cannot be mistaken for causal steps.
3. Depth-first enumerate simple paths (no repeated nodes) from `I` of length 2–5.
4. Keep a path only if the terminal node is an `outcome` node marked `is_adverse` and the
   product of edge polarities is positive (net adverse).
5. Sort, cap at 40, deduplicate by sorted node set.

This is deliberately **bounded and non-exhaustive**. Larger graphs will miss deep chains; the
cap is a compute-safety and reviewability choice. The API reports whether the cap was hit.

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
Each Monte Carlo draw samples all six independently, computes indicator formulas (documented in
`provenance.indicator_formulas`), and returns baseline/intervention medians plus p05–p95 bands
for each delta.

Sensitivity is Spearman rank correlation between each parameter and a normalized composite
of the six indicators. Reported values are **conditional on the entered ranges**. Demo ranges
are explicitly labelled estimates, not site calibration. `rainfall_factor`, `area_ha` and
`parameter_overrides` adjust the scenario; overrides replace the named triplet.

Pareto comparison evaluates five objectives (adverse risk, cost, implementation difficulty,
equity impact, time to effect) by pairwise dominance. Non-dominated alternatives are returned
as the frontier; the API never asserts a single "best" option.

## 8. Retrieval and answer grounding

Local mode embeds chunks with a deterministic hashing embedder and retrieves by cosine
similarity plus token overlap. Answers quote retrieved excerpts only. Provider mode passes
retrieved context to a configured OpenAI-compatible model and requires at least one citation
identifier in the response; otherwise it falls back to extractive mode. All provider output
is schema-validated, and any quoted excerpt must match the retrieved text.

## 9. What is synthetic

- Documents in the demo workspace are **real bibliographic records and abstracts** from
  OpenAlex/Crossref, but several lack abstracts and are metadata-only.
- The 24 uncited edges are curator-inferred bridges, labelled as such.
- Demo simulation parameter ranges are illustrative, not measured for any site.
- Pathway scores rank internal candidates; they are not external validity claims.

## 10. Known methodological limits

- Co-occurrence gap detection is a screening heuristic, not evidence of a missing mechanism.
- Path enumeration is bounded; absence of a pathway is not evidence of its impossibility.
- Confidence values are curator estimates unless extracted from a stated effect size.
- Single-reviewer demo workspace; no inter-rater reliability measured yet.
- LLM extraction path is wired but unverified without a configured provider.
