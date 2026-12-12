"""Plain HTTP retrieval adapters for live evidence research.

Every adapter is free and keyless. Each one is independently allowed to fail:
the pipeline records the failure and continues with whatever else succeeded.
Responses are cached in the database with a TTL so repeated demo runs do not
re-hit the network.
"""
from __future__ import annotations

import hashlib
import html
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from ...config import settings
from ...models import ResearchCache

logger = logging.getLogger(__name__)

USER_AGENT = "ADAPT-X/1.0 (climate adaptation research; contact: operator)"
POWER_URL = "https://power.larc.nasa.gov/api/temporal/monthly/point"
OPENALEX_URL = "https://api.openalex.org/works"
CROSSREF_URL = "https://api.crossref.org/works"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"


class RetrievalError(RuntimeError):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def cache_key(namespace: str, params: dict[str, Any]) -> str:
    raw = json.dumps(params, sort_keys=True, default=str)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
    return f"{namespace}:{digest}"


def cache_get(db: Session, key: str) -> dict[str, Any] | None:
    row = db.get(ResearchCache, key)
    if row is None:
        return None
    expires = row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < _utcnow():
        db.delete(row)
        db.commit()
        return None
    return row.payload


def cache_set(db: Session, key: str, payload: dict[str, Any]) -> None:
    now = _utcnow()
    expires = now + timedelta(hours=max(1, settings.research_cache_ttl_hours))
    row = db.get(ResearchCache, key)
    if row is None:
        row = ResearchCache(key=key, payload=payload, created_at=now, expires_at=expires)
        db.add(row)
    else:
        row.payload = payload
        row.created_at = now
        row.expires_at = expires
    db.commit()


def _client() -> httpx.Client:
    return httpx.Client(
        timeout=settings.research_timeout_seconds,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
    )


def _get_json(url: str, params: dict[str, Any]) -> Any:
    with _client() as client:
        response = client.get(url, params=params)
        if response.status_code == 429:
            raise RetrievalError(f"{url} rate limited (429).")
        response.raise_for_status()
        return response.json()


def is_http_url(value: str | None) -> bool:
    if not value or not isinstance(value, str):
        return False
    return bool(re.match(r"^https?://[^\s]+$", value.strip(), re.IGNORECASE))


# ---------------------------------------------------------------------------
# Geocoding
# ---------------------------------------------------------------------------


def geocode(db: Session, query: str, stats: dict[str, Any]) -> dict[str, Any] | None:
    query = query.strip()
    if not query:
        return None
    key = cache_key("nominatim", {"q": query.lower()})
    cached = cache_get(db, key)
    if cached is not None:
        stats["cache_hits"] = stats.get("cache_hits", 0) + 1
        return cached or None
    try:
        data = _get_json(
            NOMINATIM_URL,
            {"q": query, "format": "jsonv2", "limit": 1, "addressdetails": 0},
        )
    except (httpx.HTTPError, RetrievalError, ValueError) as exc:
        raise RetrievalError(f"Geocoding failed: {exc}") from exc
    result: dict[str, Any] | None = None
    if isinstance(data, list) and data:
        first = data[0]
        try:
            result = {
                "latitude": float(first["lat"]),
                "longitude": float(first["lon"]),
                "display_name": str(first.get("display_name") or query),
                "source": "OpenStreetMap Nominatim",
                "source_url": "https://nominatim.openstreetmap.org/",
            }
        except (KeyError, TypeError, ValueError):
            result = None
    cache_set(db, key, result or {})
    return result


# ---------------------------------------------------------------------------
# NASA POWER climatology
# ---------------------------------------------------------------------------


def _days_in_month(year: int, month: int) -> int:
    if month == 12:
        return 31
    return (datetime(year, month + 1, 1) - datetime(year, month, 1)).days


def fetch_power_climate(
    db: Session, latitude: float, longitude: float, stats: dict[str, Any]
) -> dict[str, Any]:
    end_year = _utcnow().year - 1
    start_year = end_year - 9
    key = cache_key(
        "nasa_power",
        {"lat": round(latitude, 3), "lon": round(longitude, 3), "start": start_year, "end": end_year},
    )
    cached = cache_get(db, key)
    if cached is not None:
        stats["cache_hits"] = stats.get("cache_hits", 0) + 1
        return cached
    data = _get_json(
        POWER_URL,
        {
            "parameters": "PRECTOTCORR,T2M",
            "community": "AG",
            "longitude": round(longitude, 4),
            "latitude": round(latitude, 4),
            "start": start_year,
            "end": end_year,
            "format": "JSON",
        },
    )
    try:
        parameters = data["properties"]["parameter"]
        precip = parameters["PRECTOTCORR"]
        temperature = parameters["T2M"]
    except (KeyError, TypeError) as exc:
        raise RetrievalError("NASA POWER response did not contain the expected parameters.") from exc

    monthly_precip: list[float] = []
    monthly_temp: list[float] = []
    for key_month, value in precip.items():
        if not re.fullmatch(r"\d{6}", str(key_month)):
            continue
        if value is None or float(value) <= -900:
            continue
        year = int(str(key_month)[:4])
        month = int(str(key_month)[4:])
        # POWER also emits annual aggregate keys (e.g. YYYY13); keep months only.
        if not 1 <= month <= 12:
            continue
        days = _days_in_month(year, month)
        monthly_precip.append(float(value) * days)
        temp_value = temperature.get(key_month)
        if temp_value is not None and float(temp_value) > -900:
            monthly_temp.append(float(temp_value))
    if not monthly_precip:
        raise RetrievalError("NASA POWER returned no usable monthly precipitation values.")

    annual_total = sum(monthly_precip) / 10.0
    result = {
        "annual_precip_mm": round(annual_total, 1),
        "mean_temp_c": round(sum(monthly_temp) / len(monthly_temp), 2) if monthly_temp else None,
        "period": f"{start_year}-{end_year}",
        "latitude": round(latitude, 4),
        "longitude": round(longitude, 4),
        "months_used": len(monthly_precip),
        "source": "NASA POWER (MERRA-2 reanalysis climatology)",
        "source_url": f"https://power.larc.nasa.gov/data-access-viewer/",
        "dataset_id": "POWER_DAILY/MONTHLY PRECTOTCORR, T2M",
        "update_frequency": "Monthly, with latency; this is reanalysis climatology, not a live gauge reading.",
    }
    cache_set(db, key, result)
    return result


# ---------------------------------------------------------------------------
# Literature
# ---------------------------------------------------------------------------


def _reconstruct_abstract(inverted: Any) -> str:
    if not isinstance(inverted, dict) or not inverted:
        return ""
    positions: list[tuple[int, str]] = []
    for word, indexes in inverted.items():
        if not isinstance(indexes, list):
            continue
        for index in indexes:
            if isinstance(index, int):
                positions.append((index, word))
    positions.sort(key=lambda item: item[0])
    text = " ".join(word for _, word in positions)
    return re.sub(r"\s+", " ", text).strip()


def _strip_markup(value: str | None) -> str:
    if not value:
        return ""
    text = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def fetch_openalex(
    db: Session, query: str, limit: int, stats: dict[str, Any]
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "search": query,
        "filter": "has_abstract:true",
        "per-page": max(1, min(limit, 25)),
        "sort": "relevance_score:desc",
        "select": (
            "id,doi,title,publication_year,abstract_inverted_index,authorships,"
            "primary_location,type"
        ),
    }
    if settings.research_contact_email:
        params["mailto"] = settings.research_contact_email
    key = cache_key("openalex", params)
    cached = cache_get(db, key)
    if cached is not None:
        stats["cache_hits"] = stats.get("cache_hits", 0) + 1
        return cached.get("items", [])
    data = _get_json(OPENALEX_URL, params)
    items: list[dict[str, Any]] = []
    for work in data.get("results", []) if isinstance(data, dict) else []:
        abstract = _reconstruct_abstract(work.get("abstract_inverted_index"))
        if not abstract:
            continue
        authors = [
            str(author.get("author", {}).get("display_name") or "")
            for author in (work.get("authorships") or [])[:6]
        ]
        location = work.get("primary_location") or {}
        source = location.get("source") or {}
        venue = source.get("display_name")
        url = location.get("landing_page_url") or work.get("doi")
        items.append(
            {
                "external_id": work.get("id"),
                "title": _strip_markup(work.get("title")) or "Untitled work",
                "authors": [author for author in authors if author],
                "year": work.get("publication_year"),
                "venue": venue,
                "doi": (work.get("doi") or "").replace("https://doi.org/", "") or None,
                "url": url if is_http_url(url) else None,
                "abstract": abstract,
                "source_type": "journal_article"
                if (work.get("type") or "article") == "article"
                else "scientific_report",
                "source_class": "peer_reviewed",
                "publisher": venue,
            }
        )
    cache_set(db, key, {"items": items})
    return items


def fetch_crossref(
    db: Session, query: str, limit: int, stats: dict[str, Any]
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "query.bibliographic": query,
        "rows": max(1, min(limit, 20)),
        "filter": "has-abstract:true",
        "select": "DOI,title,author,issued,container-title,abstract,URL,type",
    }
    if settings.research_contact_email:
        params["mailto"] = settings.research_contact_email
    key = cache_key("crossref", params)
    cached = cache_get(db, key)
    if cached is not None:
        stats["cache_hits"] = stats.get("cache_hits", 0) + 1
        return cached.get("items", [])
    data = _get_json(CROSSREF_URL, params)
    items: list[dict[str, Any]] = []
    for work in (data.get("message", {}) or {}).get("items", []):
        abstract = _strip_markup(work.get("abstract"))
        if not abstract:
            continue
        authors = [
            " ".join(
                part
                for part in [author.get("given"), author.get("family")]
                if part
            )
            for author in (work.get("author") or [])[:6]
        ]
        issued = (work.get("issued", {}) or {}).get("date-parts") or [[None]]
        year = issued[0][0] if issued and issued[0] else None
        url = work.get("URL")
        items.append(
            {
                "external_id": work.get("DOI"),
                "title": _strip_markup((work.get("title") or ["Untitled work"])[0]),
                "authors": [author for author in authors if author],
                "year": year if isinstance(year, int) else None,
                "venue": (work.get("container-title") or [None])[0],
                "doi": work.get("DOI"),
                "url": url if is_http_url(url) else None,
                "abstract": abstract,
                "source_type": "journal_article"
                if (work.get("type") or "article") == "journal-article"
                else "scientific_report",
                "source_class": "peer_reviewed",
                "publisher": (work.get("container-title") or [None])[0],
            }
        )
    cache_set(db, key, {"items": items})
    return items
