"""Live evidence research pipeline.

The pipeline is deliberately deterministic-first. Retrieved sources are stored
with provenance, numeric work is done in Python, and an optional single LLM
call may only propose relationships whose supporting sentence already exists
verbatim in the retrieved material. Every stage can fail independently; the
run degrades to an explicitly labelled limited-evidence result instead of
inventing data.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ...config import settings
from ...database import SessionLocal
from ...models import ResearchRun
from ...schemas import AnalysisExtractRequest, ResearchStartRequest
from ..extraction import _extract_from_sentence, extract_analysis_draft
from ..llm import LLMUnavailable, LLMValidationError, get_llm_client
from .adapters import (
    RetrievalError,
    fetch_crossref,
    fetch_openalex,
    fetch_power_climate,
    geocode,
    is_http_url,
)

logger = logging.getLogger(__name__)

STAGE_DEFS: list[tuple[str, str]] = [
    ("understand", "Understanding intervention"),
    ("location", "Identifying location"),
    ("climate", "Searching environmental datasets"),
    ("literature", "Retrieving scientific research"),
    ("validate", "Validating evidence"),
    ("extract", "Extracting findings and relationships"),
    ("simulation", "Preparing simulation inputs"),
    ("finalize", "Finalising research record"),
]

TOPIC_TERMS = {
    "flood_protection": ["flood", "rainfall", "river", "embankment", "monsoon"],
    "hydropower": ["hydropower", "river flow", "sediment", "glacier", "monsoon"],
    "afforestation_reforestation": ["forest", "rainfall", "erosion", "watershed", "carbon"],
    "agricultural_adaptation": ["agriculture", "rainfall", "drought", "soil", "irrigation"],
    "urban_drainage": ["urban flood", "rainfall", "stormwater", "drainage", "monsoon"],
    "urban_cooling": ["urban heat", "temperature", "green infrastructure", "shade"],
    "road_development": ["road", "landslide", "rainfall", "slope", "erosion"],
    "wetland_restoration": ["wetland", "flood", "biodiversity", "water quality"],
    "solar_energy": ["solar", "irradiance", "temperature", "cloud"],
    "water_supply": ["water supply", "rainfall", "groundwater", "drought"],
    "land_restoration": [
        "land restoration",
        "soil remediation",
        "contaminated soil",
        "heavy metals",
        "revegetation",
    ],
    "soil_remediation": [
        "soil remediation",
        "contaminated soil",
        "heavy metal",
        "soil contamination",
    ],
    "industrial_pollution_remediation": [
        "industrial pollution",
        "contaminated site",
        "groundwater contamination",
        "soil contamination",
    ],
    "ecological_restoration": [
        "ecological restoration",
        "ecosystem restoration",
        "biodiversity",
        "native vegetation",
    ],
    "wastewater_treatment": [
        "wastewater",
        "water quality",
        "sewage treatment",
        "pollutant load",
    ],
}

EVIDENCE_KEYWORDS = [
    "rainfall",
    "precipitation",
    "temperature",
    "flood",
    "drought",
    "monsoon",
    "river",
    "erosion",
    "sediment",
    "glacier",
    "groundwater",
    "soil",
    "vegetation",
    "forest",
    "heat",
    "runoff",
    "landslide",
    "water quality",
    "crop",
    "irrigation",
]

FRESHNESS_NOTE_YEARS = 15


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def stage_state() -> list[dict[str, Any]]:
    return [
        {"key": key, "label": label, "status": "pending", "detail": ""}
        for key, label in STAGE_DEFS
    ]


def create_research_run(db: Session, payload: ResearchStartRequest) -> ResearchRun:
    run = ResearchRun(
        id=f"res_{uuid.uuid4().hex[:16]}",
        status="queued",
        stage="queued",
        stages=stage_state(),
        request=payload.model_dump(),
        draft={},
        evidence=[],
        relationships=[],
        sources=[],
        climate={},
        simulation_inputs={},
        missing=[],
        notes=[],
        failures=[],
        cache_hits=0,
        llm_mode="deterministic-local",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _set_stage(
    db: Session, run: ResearchRun, key: str, status: str, detail: str = ""
) -> None:
    stages = [dict(stage) for stage in (run.stages or [])]
    for stage in stages:
        if stage.get("key") == key:
            stage["status"] = status
            if detail:
                stage["detail"] = detail[:400]
            break
    run.stages = stages
    if status == "running":
        run.stage = key
    run.status = "running"
    db.commit()


def _add_failure(run: ResearchRun, stage: str, source: str, error: str) -> None:
    failures = list(run.failures or [])
    failures.append(
        {
            "stage": stage,
            "source": source,
            "error": str(error)[:300],
            "at": _utcnow().isoformat(),
        }
    )
    run.failures = failures


def _norm_title(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def _source_id(source: dict[str, Any]) -> str:
    seed = (
        (source.get("doi") or "").lower()
        or (source.get("external_id") or "").lower()
        or (source.get("url") or "").lower()
        or _norm_title(source.get("title", ""))
    )
    return f"src_{uuid.uuid5(uuid.NAMESPACE_URL, seed).hex[:16]}"


def _mentions_location(text: str, location: str) -> bool:
    tokens = [
        token.lower()
        for token in re.findall(r"[A-Za-z]{4,}", location or "")
        if token.lower() not in {"nepal", "default", "research", "mode"}
    ]
    if not tokens:
        return False
    lower = text.lower()
    return any(token in lower for token in tokens)


def _dedupe_sources(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for item in items:
        key = (item.get("doi") or "").lower() or _norm_title(item.get("title", ""))
        if not key:
            continue
        if key in merged:
            continue
        merged[key] = item
    return list(merged.values())


def _relevant_sentences(abstract: str, limit: int = 4) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", abstract or "")
    hits: list[str] = []
    for sentence in sentences:
        clean = sentence.strip()
        if len(clean) < 40 or len(clean) > 600:
            continue
        if any(term in clean.lower() for term in EVIDENCE_KEYWORDS):
            hits.append(clean)
        if len(hits) >= limit:
            break
    return hits


def _classify_evidence(sentence: str) -> str:
    lower = sentence.lower()
    if re.search(r"\d+(\.\d+)?\s*(%|mm|cm|m\b|°c|degree|celsius)", lower):
        if "project" in lower or "scenario" in lower or "model" in lower:
            return "projected_quantitative"
        return "observed_quantitative"
    if "project" in lower or "scenario" in lower or "model" in lower:
        return "projected"
    if "observ" in lower or "measur" in lower or "trend" in lower:
        return "observational"
    return "association"


def _publication_date(year: int | None) -> str | None:
    return f"{year}-01-01" if year else None


def _assemble_sources(
    items: list[dict[str, Any]], location: str, notes: list[str]
) -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    now = _utcnow().isoformat()
    for item in items:
        url = item.get("url")
        if url and not is_http_url(url):
            notes.append(
                f"Discarded invalid source URL on '{item.get('title', 'untitled')}'."
            )
            url = None
        abstract = item.get("abstract") or ""
        source = {
            "id": _source_id(item),
            "title": (item.get("title") or "Untitled work")[:512],
            "authors": list(item.get("authors") or [])[:6],
            "year": item.get("year"),
            "venue": item.get("venue"),
            "doi": item.get("doi"),
            "url": url,
            "source_type": item.get("source_type") or "scientific_report",
            "source_class": item.get("source_class") or "peer_reviewed",
            "retrieval_date": now,
            "publication_date": _publication_date(item.get("year")),
            "geographic_relevance": (
                f"{location} (location terms appear in retrieved metadata)"
                if _mentions_location(f"{item.get('title', '')} {abstract}", location)
                else "unstated in retrieved metadata"
            ),
            "temporal_coverage": (
                f"publication year {item.get('year')}; observation period not stated in metadata"
                if item.get("year")
                else "unstated"
            ),
            "verification_status": "retrieved_not_independently_verified",
            "abstract": abstract[:4000],
            "dataset_id": item.get("dataset_id"),
            "publisher": item.get("publisher"),
        }
        age = _utcnow().year - item["year"] if item.get("year") else None
        if age is not None and age > FRESHNESS_NOTE_YEARS:
            notes.append(
                f"Source '{source['title'][:80]}' is {age} years old; retained for "
                "mechanism evidence, not as current local measurements."
            )
        sources.append(source)
    return sources


def _build_queries(
    draft: dict[str, Any], location: str, objectives: list[str] | None = None
) -> list[str]:
    """Compose retrieval queries from category, location, benefits and objectives.

    Queries are only search strings sent to OpenAlex/Crossref. Nothing is
    fabricated: if retrieval returns no records the run records that failure.
    """
    intervention_type = draft.get("intervention_type", "")
    label = draft.get("title", "").split(" — ")[0]
    terms = TOPIC_TERMS.get(intervention_type, [])
    benefits = [str(item) for item in (draft.get("intended_benefits") or []) if item]
    benefit_terms = " ".join(benefits[:2]) if benefits else ""
    objective_terms = " ".join(objectives[:2]) if objectives else ""
    queries = [
        f"{location} {label} climate adaptation",
        f"{location} {' '.join(terms[:3])} impacts".strip(),
        f"{location} {benefit_terms} adaptation evidence".strip()
        if benefit_terms
        else f"{location} rainfall temperature trends Nepal",
    ]
    if objective_terms:
        queries.append(f"{location} {objective_terms} outcomes")
    seen: set[str] = set()
    unique: list[str] = []
    for query in queries:
        key = " ".join(query.lower().split())
        if key in seen or len(key) < 8:
            continue
        seen.add(key)
        unique.append(" ".join(query.split()))
    return unique[:4]


def _llm_refine_queries(
    run: ResearchRun, draft: dict[str, Any], location: str
) -> list[str]:
    """Optional bounded provider call that proposes extra search strings only.

    The provider may not add sources, findings or citations here. Its output is
    limited to alternative query wording; returned queries still go through the
    same OpenAlex/Crossref retrieval and provenance recording.
    """
    if not settings.llm_configured:
        return []
    prompt = (
        "Propose at most 2 alternative literature-search query strings for the "
        "intervention below, aimed at peer-reviewed environmental evidence in "
        "OpenAlex or Crossref. Each query must be a plain string of search terms, "
        "not a citation, not a finding, not a URL. Return a JSON object with key "
        "'queries' holding a list of strings.\n\n"
        f"INTERVENTION: {str(run.request.get('description', ''))[:1200]}\n"
        f"CATEGORY: {draft.get('intervention_type')}\n"
        f"LOCATION: {location}\n"
        f"BENEFITS: {', '.join(draft.get('intended_benefits') or [])}"
    )
    try:
        raw = get_llm_client().complete_json(
            "You are a literature-search assistant. Return JSON only, with search "
            "strings and no citations or invented facts.",
            prompt,
        )
    except (LLMUnavailable, LLMValidationError, ValueError) as exc:
        _add_failure(run, "literature", "LLM query refinement", str(exc))
        return []
    if not isinstance(raw, dict):
        return []
    proposed = raw.get("queries")
    if not isinstance(proposed, list):
        return []
    cleaned: list[str] = []
    for item in proposed[:2]:
        if not isinstance(item, str):
            continue
        text = " ".join(item.split())[:220]
        if 8 <= len(text) <= 220:
            cleaned.append(text)
    return cleaned


def _build_climate_evidence(
    climate: dict[str, Any], location: str, draft: dict[str, Any]
) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    now = _utcnow().isoformat()
    precip = climate.get("annual_precip_mm")
    if precip is not None:
        evidence.append(
            {
                "claim": (
                    f"The NASA POWER reanalysis climatology for the assessment "
                    f"coordinates reports about {precip} mm annual precipitation "
                    f"over {climate.get('period')}."
                ),
                "detail": climate.get("update_frequency", ""),
                "source_name": climate.get("source", "NASA POWER"),
                "source_url": climate.get("source_url"),
                "source_class": "institutional_dataset",
                "publication_date": None,
                "retrieval_date": now,
                "geographic_relevance": (
                    f"{location}; grid cell {climate.get('latitude')}, "
                    f"{climate.get('longitude')}"
                ),
                "temporal_coverage": climate.get("period", "unstated"),
                "evidence_type": "reanalysis_climatology",
                "verification_status": "retrieved_not_independently_verified",
                "confidence": None,
            }
        )
    temp = climate.get("mean_temp_c")
    if temp is not None:
        evidence.append(
            {
                "claim": (
                    f"Mean 2 m air temperature for the assessment coordinates is "
                    f"about {temp} °C over {climate.get('period')} in the same "
                    "NASA POWER reanalysis series."
                ),
                "detail": "Monthly means aggregated by the research pipeline.",
                "source_name": climate.get("source", "NASA POWER"),
                "source_url": climate.get("source_url"),
                "source_class": "institutional_dataset",
                "publication_date": None,
                "retrieval_date": now,
                "geographic_relevance": f"{location} grid cell",
                "temporal_coverage": climate.get("period", "unstated"),
                "evidence_type": "reanalysis_climatology",
                "verification_status": "retrieved_not_independently_verified",
                "confidence": None,
            }
        )
    variables = draft.get("environmental_variables") or []
    if variables:
        evidence.append(
            {
                "claim": (
                    "The intervention draft identifies these environmental "
                    "variables as relevant: " + ", ".join(variables[:8]) + "."
                ),
                "detail": "Derived from the intervention extraction stage.",
                "source_name": "ADAPT-X intervention extraction",
                "source_url": None,
                "source_class": "model_inference",
                "publication_date": None,
                "retrieval_date": now,
                "geographic_relevance": location,
                "temporal_coverage": "not applicable",
                "evidence_type": "model_derived",
                "verification_status": "not_external_evidence",
                "confidence": None,
            }
        )
    return evidence


def _evidence_from_source(
    source: dict[str, Any], location: str
) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    for sentence in _relevant_sentences(source.get("abstract", "")):
        evidence.append(
            {
                "claim": sentence,
                "detail": "Sentence retained verbatim from the retrieved abstract.",
                "source_name": source["title"],
                "source_url": source.get("url"),
                "source_class": source.get("source_class", "peer_reviewed"),
                "publication_date": source.get("publication_date"),
                "retrieval_date": source["retrieval_date"],
                "geographic_relevance": source.get("geographic_relevance", "unstated"),
                "temporal_coverage": source.get("temporal_coverage", "unstated"),
                "evidence_type": _classify_evidence(sentence),
                "verification_status": "retrieved_not_independently_verified",
                "confidence": None,
            }
        )
    return evidence


def _relationships_from_evidence(
    evidence: list[dict[str, Any]], source_by_id: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    relationships: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for item in evidence:
        if not item.get("source_url"):
            continue
        for hit in _extract_from_sentence(item.get("claim", "")):
            key = (
                hit["subject"].lower(),
                hit["target"].lower(),
                hit["relation_type"],
            )
            if key in seen:
                continue
            seen.add(key)
            source = next(
                (
                    value
                    for value in source_by_id.values()
                    if value.get("title") == item.get("source_name")
                ),
                None,
            )
            relationships.append(
                {
                    "subject": hit["subject"],
                    "target": hit["target"],
                    "relation_type": hit["relation_type"],
                    "evidence_class": hit["evidence_class"],
                    "confidence": hit["confidence"],
                    "excerpt": item["claim"],
                    "source_id": source["id"] if source else None,
                    "conditions": [
                        "Extracted by a sentence pattern; expert review required.",
                        "Applicability outside the source's stated geography is unverified.",
                    ],
                    "geo_scope": item.get("geographic_relevance", "unstated"),
                    "validation_status": "evidence_supported_pending_review",
                }
            )
            if len(relationships) >= 8:
                return relationships
    return relationships


def _llm_relationships(
    run: ResearchRun, evidence: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """One bounded provider call, verified against retrieved excerpts."""
    if not settings.llm_configured or not evidence:
        return []
    usable = [item for item in evidence if item.get("source_url")][:10]
    if not usable:
        return []
    material = "\n\n".join(
        f"[{index + 1}] SOURCE: {item.get('source_name')}\nTEXT: {item.get('claim')}"
        for index, item in enumerate(usable)
    )
    prompt = (
        "Below is retrieved evidence for a climate adaptation assessment. "
        "Propose at most 5 directional environmental relationships that are "
        "explicitly stated in the supplied text. For each relationship return "
        "JSON keys: subject, target, relation_type, evidence_class, confidence "
        "(0-1), excerpt (a verbatim sentence from the supplied text), conditions "
        "(list), source_index (1-based index of the source). Do not add any "
        "relationship that is not directly supported by a supplied sentence. "
        "Return a JSON object with key 'relationships'.\n\n" + material
    )
    try:
        raw = get_llm_client().complete_json(
            "You are a research analyst. Use only supplied retrieved excerpts. "
            "Return JSON only.",
            prompt,
        )
    except (LLMUnavailable, LLMValidationError, ValueError) as exc:
        _add_failure(run, "extract", "LLM provider", f"Refinement failed: {exc}")
        return []
    if not isinstance(raw, dict):
        _add_failure(run, "extract", "LLM provider", "Malformed non-object response.")
        return []
    proposed = raw.get("relationships")
    if not isinstance(proposed, list):
        _add_failure(run, "extract", "LLM provider", "Response missing relationships list.")
        return []
    verified: list[dict[str, Any]] = []
    for item in proposed[:5]:
        if not isinstance(item, dict):
            continue
        excerpt = str(item.get("excerpt") or "").strip()
        if not excerpt:
            continue
        matched = next(
            (
                candidate
                for candidate in usable
                if excerpt[:200].lower() in (candidate.get("claim") or "").lower()
            ),
            None,
        )
        if matched is None:
            _add_failure(
                run,
                "extract",
                "LLM provider",
                "Rejected proposed relationship: excerpt not found in retrieved material.",
            )
            continue
        subject = str(item.get("subject") or "").strip()
        target = str(item.get("target") or "").strip()
        if not subject or not target or subject.lower() == target.lower():
            continue
        try:
            confidence = float(item.get("confidence", 0.4))
        except (TypeError, ValueError):
            confidence = 0.4
        verified.append(
            {
                "subject": subject[:160],
                "target": target[:160],
                "relation_type": str(item.get("relation_type") or "influences")[:64],
                "evidence_class": str(item.get("evidence_class") or "association")[:48],
                "confidence": max(0.0, min(1.0, confidence)),
                "excerpt": matched.get("claim", excerpt)[:600],
                "source_id": None,
                "conditions": [
                    "Provider proposal verified against a retrieved excerpt.",
                    "Expert review still required before scientific use.",
                ],
                "geo_scope": matched.get("geographic_relevance", "unstated"),
                "validation_status": "evidence_supported_pending_review",
            }
        )
    if verified:
        run.llm_mode = "provider-excerpt-verified"
    return verified


def _conflict_notes(evidence: list[dict[str, Any]]) -> list[str]:
    buckets: dict[str, set[str]] = {}
    for item in evidence:
        claim = (item.get("claim") or "").lower()
        for term in ["rainfall", "flood", "temperature", "drought"]:
            if term not in claim:
                continue
            direction = ""
            if re.search(r"\b(increase|rising|higher|intensif)\w*", claim):
                direction = "increase"
            elif re.search(r"\b(decrease|declin|lower|reduc)\w*", claim):
                direction = "decrease"
            if direction:
                buckets.setdefault(term, set()).add(direction)
    return [
        f"Retrieved sources disagree on the direction of change for {term}; "
        "this remains contested evidence."
        for term, directions in buckets.items()
        if len(directions) > 1
    ]


def _run_pipeline(db: Session, run: ResearchRun) -> None:
    request = ResearchStartRequest(**(run.request or {}))
    stats: dict[str, Any] = {"cache_hits": 0}
    notes: list[str] = []
    missing: list[str] = []

    # 1. Understand the intervention.
    _set_stage(db, run, "understand", "running")
    draft_model = extract_analysis_draft(
        AnalysisExtractRequest(
            intervention_text=request.description,
            location=request.location,
            time_horizon_years=request.time_horizon_years,
            intervention_type=request.intervention_type,
        )
    )
    draft = draft_model.model_dump()
    if request.latitude is not None and request.longitude is not None:
        draft["latitude"] = request.latitude
        draft["longitude"] = request.longitude
        draft["location"] = request.location or draft["location"]
    run.draft = draft
    run.notes = notes
    db.commit()
    _set_stage(
        db,
        run,
        "understand",
        "done",
        f"Intervention type: {draft.get('intervention_type')}",
    )

    # 2. Identify the location.
    _set_stage(db, run, "location", "running")
    latitude = draft.get("latitude")
    longitude = draft.get("longitude")
    geo: dict[str, Any] | None = None
    if latitude is None or longitude is None:
        try:
            geo = geocode(db, request.location or draft.get("location", "Nepal"), stats)
        except RetrievalError as exc:
            _add_failure(run, "location", "OpenStreetMap Nominatim", str(exc))
            notes.append(
                "Coordinates could not be resolved from the location text; "
                "climate retrieval was skipped and the assessment is limited."
            )
        if geo:
            latitude = geo.get("latitude")
            longitude = geo.get("longitude")
            draft["latitude"] = latitude
            draft["longitude"] = longitude
            draft["geocoded_display_name"] = geo.get("display_name")
            run.draft = draft
    else:
        notes.append("Coordinates supplied by the requester were used directly.")
    if latitude is None or longitude is None:
        missing.append("Coordinates for the stated location")
    _set_stage(
        db,
        run,
        "location",
        "done" if latitude is not None else "failed",
        f"{latitude}, {longitude}" if latitude is not None else "No coordinates",
    )

    # 3. Environmental datasets.
    _set_stage(db, run, "climate", "running")
    climate: dict[str, Any] = {}
    if latitude is not None and longitude is not None:
        try:
            climate = fetch_power_climate(db, latitude, longitude, stats)
        except (RetrievalError, ValueError) as exc:
            _add_failure(run, "climate", "NASA POWER", str(exc))
            missing.append("Retrieved rainfall and temperature climatology")
    else:
        missing.append("Retrieved rainfall and temperature climatology")
    run.climate = climate
    db.commit()
    _set_stage(
        db,
        run,
        "climate",
        "done" if climate else "failed",
        (
            f"{climate.get('annual_precip_mm')} mm/yr, {climate.get('period')}"
            if climate
            else "No dataset response"
        ),
    )

    # 4. Literature retrieval.
    _set_stage(db, run, "literature", "running")
    location = request.location or draft.get("location") or "Nepal"
    papers: list[dict[str, Any]] = []
    queries = _build_queries(draft, location)
    if request.use_llm:
        extra = _llm_refine_queries(run, draft, location)
        if extra:
            seen = {" ".join(query.lower().split()) for query in queries}
            for query in extra:
                key = " ".join(query.lower().split())
                if key not in seen:
                    seen.add(key)
                    queries.append(query)
            notes.append(
                "Additional literature search strings proposed by the configured "
                "provider were used only as retrieval queries; all returned sources "
                "carry normal provenance."
            )
    run.notes = notes
    for index, query in enumerate(queries):
        items: list[dict[str, Any]] = []
        try:
            items = fetch_openalex(
                db, query, max(2, settings.research_max_papers // 2), stats
            )
        except RetrievalError as exc:
            _add_failure(run, "literature", f"OpenAlex query {index + 1}", str(exc))
        if not items:
            try:
                items = fetch_crossref(
                    db, query, max(2, settings.research_max_papers // 2), stats
                )
            except RetrievalError as exc:
                _add_failure(run, "literature", f"Crossref query {index + 1}", str(exc))
        papers.extend(items)
        if len(papers) >= settings.research_max_papers:
            break
    if not papers and queries:
        try:
            papers = fetch_crossref(db, queries[0], settings.research_max_papers, stats)
        except RetrievalError as exc:
            _add_failure(run, "literature", "Crossref fallback", str(exc))
    run.cache_hits = stats.get("cache_hits", 0)
    db.commit()
    _set_stage(
        db,
        run,
        "literature",
        "done" if papers else "failed",
        f"{len(papers)} candidate sources",
    )

    # 5. Validate and deduplicate sources.
    _set_stage(db, run, "validate", "running")
    deduped = _dedupe_sources(papers)[: settings.research_max_papers]
    sources = _assemble_sources(deduped, location, notes)
    run.sources = sources
    run.notes = notes
    db.commit()
    _set_stage(
        db,
        run,
        "validate",
        "done",
        f"{len(sources)} validated source records",
    )

    # 6. Extract findings and relationships.
    _set_stage(db, run, "extract", "running")
    evidence = _build_climate_evidence(climate, location, draft)
    if climate:
        notes.append(
            "NASA POWER values are gridded reanalysis climatology, not live gauge "
            "measurements; observation latency applies."
        )
    for source in sources:
        evidence.extend(_evidence_from_source(source, location))
    source_by_id = {source["id"]: source for source in sources}
    relationships = _relationships_from_evidence(evidence, source_by_id)
    if request.use_llm:
        llm_rel = _llm_relationships(run, evidence)
        if llm_rel:
            relationships.extend(llm_rel)
    if not sources:
        missing.append("Peer-reviewed or institutional literature from OpenAlex/Crossref")
    if not evidence:
        missing.append("Any retrieved evidence statements")
    conflict_notes = _conflict_notes(evidence)
    notes.extend(conflict_notes)
    run.evidence = evidence
    run.relationships = relationships
    run.notes = notes
    run.missing = missing
    run.cache_hits = stats.get("cache_hits", 0)
    db.commit()
    _set_stage(
        db,
        run,
        "extract",
        "done" if evidence else "failed",
        f"{len(evidence)} evidence items, {len(relationships)} candidate relationships",
    )

    # 7. Prepare simulation inputs. Python does the arithmetic.
    _set_stage(db, run, "simulation", "running")
    simulation_inputs: dict[str, Any] = {
        "latitude": latitude,
        "longitude": longitude,
        "climate_period": climate.get("period"),
        "rainfall_factor_suggested": None,
        "rainfall_factor_default": 1.0,
        "formula": (
            "clamp(annual_precipitation_mm / 1200, 0.5, 1.5); "
            "a transparent heuristic, not a calibrated hydrological model"
        ),
        "source": climate.get("source"),
        "source_url": climate.get("source_url"),
        "uncertainty_role": "assumption_with_sensitivity",
        "missing_variables": [
            "Local gauge rainfall series",
            "River network and floodplain delineation",
            "Elevation and land-use layers",
            "Population exposure layer",
        ],
    }
    precip = climate.get("annual_precip_mm")
    if precip is not None:
        factor = max(0.5, min(1.5, float(precip) / 1200.0))
        simulation_inputs["rainfall_factor_suggested"] = round(factor, 3)
        simulation_inputs["rainfall_factor_default"] = round(factor, 3)
        notes.append(
            f"Simulation rainfall factor {factor:.2f} is derived from retrieved "
            "annual precipitation using a labelled heuristic."
        )
    else:
        missing.append("Rainfall-based simulation factor; engine default 1.0 used")
        simulation_inputs["rainfall_factor_assumption"] = (
            "Default factor 1.0 used because no retrieved climatology was available."
        )
    run.simulation_inputs = simulation_inputs
    run.missing = missing
    run.notes = notes
    run.cache_hits = stats.get("cache_hits", 0)
    db.commit()
    _set_stage(
        db,
        run,
        "simulation",
        "done",
        (
            f"Rainfall factor {simulation_inputs['rainfall_factor_suggested']}"
            if simulation_inputs["rainfall_factor_suggested"] is not None
            else "Default rainfall factor 1.0"
        ),
    )

    # 8. Finalise.
    _set_stage(db, run, "finalize", "running")
    complete = bool(climate) and bool(sources) and len(evidence) >= 2
    run.status = "complete" if complete else "complete_limited"
    run.stage = "finalize"
    run.completed_at = _utcnow()
    run.cache_hits = stats.get("cache_hits", 0)
    stages = [dict(stage) for stage in (run.stages or [])]
    for stage in stages:
        if stage.get("key") == "finalize":
            stage["status"] = "done"
            stage["detail"] = (
                "Evidence-complete research run"
                if complete
                else "Limited-evidence run; gaps are listed"
            )
    run.stages = stages
    db.commit()


def execute_research(run_id: str) -> None:
    """Background entry point. Owns its session so request-scoped sessions close."""
    db = SessionLocal()
    try:
        run = db.get(ResearchRun, run_id)
        if run is None:
            logger.warning("Research run %s no longer exists.", run_id)
            return
        try:
            _run_pipeline(db, run)
        except Exception as exc:  # noqa: BLE001 - recorded, never silent
            logger.exception("Research run %s failed.", run_id)
            db.rollback()
            run = db.get(ResearchRun, run_id)
            if run is not None:
                run.status = "failed"
                _add_failure(run, run.stage or "pipeline", "pipeline", str(exc))
                run.completed_at = _utcnow()
                stages = [dict(stage) for stage in (run.stages or [])]
                current = run.stage
                for stage in stages:
                    if stage.get("key") == current:
                        stage["status"] = "failed"
                        stage["detail"] = "Pipeline error; see failures."
                run.stages = stages
                db.commit()
    finally:
        db.close()


def research_payload(run: ResearchRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "analysis_id": run.analysis_id,
        "status": run.status,
        "stage": run.stage,
        "stages": run.stages or [],
        "request": run.request or {},
        "draft": run.draft or {},
        "evidence": run.evidence or [],
        "relationships": run.relationships or [],
        "sources": run.sources or [],
        "climate": run.climate or {},
        "simulation_inputs": run.simulation_inputs or {},
        "missing": run.missing or [],
        "notes": run.notes or [],
        "failures": run.failures or [],
        "cache_hits": run.cache_hits or 0,
        "llm_mode": run.llm_mode or "deterministic-local",
        "created_at": run.created_at,
        "updated_at": run.updated_at,
        "completed_at": run.completed_at,
    }
