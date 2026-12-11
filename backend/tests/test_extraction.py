"""Local extraction rules and provenance tests."""
from __future__ import annotations

from app.schemas import AnalysisExtractRequest
from app.services.extraction import _extract_from_sentence, extract_analysis_draft


def test_extracts_afforestation_category_and_nepal_location():
    draft = extract_analysis_draft(
        AnalysisExtractRequest(
            intervention_text=(
                "Restore degraded community forest in Kavre, Nepal with native broadleaf "
                "species to sequester carbon and improve dry-season water availability."
            )
        )
    )
    assert draft.intervention_type == "afforestation_reforestation"
    assert draft.matched_intervention_node_id == "int_afforestation"
    assert "Nepal" in draft.location
    assert draft.extraction_mode == "deterministic-local"
    assert any("proposal" in assumption for assumption in draft.assumptions)
    assert 0.5 <= draft.confidence <= 1.0


def test_unmatched_intervention_is_explicit_not_invented():
    draft = extract_analysis_draft(
        AnalysisExtractRequest(
            intervention_text=(
                "Deploy a speculative atmospheric processor to reorganize regional weather "
                "patterns over the Kathmandu Valley."
            )
        )
    )
    assert draft.intervention_type == "unclassified"
    assert draft.matched_intervention_node_id is None
    assert any("No supported intervention category" in note for note in draft.notes)


def test_sentence_pattern_marks_reduction_polarity():
    hits = _extract_from_sentence(
        "Forest restoration decreases annual water yield in dry catchments."
    )
    assert hits
    hit = hits[0]
    assert hit["relation_type"] == "decreases"
    assert hit["polarity"] == -1
    assert "Forest restoration" in hit["sentence"]
