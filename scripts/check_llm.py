"""Verify the configured OpenAI-compatible provider end to end.

Usage:
    python scripts/check_llm.py

Exits 0 when the provider returns schema-valid JSON, 2 when no provider is
configured, 1 on a transport or validation failure. Never prints the API key.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import settings  # noqa: E402
from app.services.llm import (  # noqa: E402
    LLMUnavailable,
    LLMValidationError,
    get_llm_client,
)

SAMPLE = (
    "Mixed native forest restoration on degraded mid-hill slopes reduced "
    "annual water yield in three of five paired catchments, while dry-season "
    "flow responses were mixed. Soil erosion declined where ground cover "
    "recovered. The authors caution that transferability to other catchments "
    "is limited by differences in rainfall regime and soil depth."
)

SYSTEM = (
    "Extract evidence as one JSON object, never an array. Every statement must be "
    "supported by the supplied text. Return exactly these keys: finding (string), "
    "direction (increase, decrease or mixed), stated_limitation (string). Do not "
    "invent numbers. If the text contains several findings, use the first one."
)


def main() -> int:
    if not settings.llm_configured:
        print("No provider configured. Set all three variables, then rerun:")
        print("  PARADOX_LLM_BASE_URL   e.g. https://generativelanguage.googleapis.com/v1beta/openai/")
        print("  PARADOX_LLM_API_KEY    your key (never committed)")
        print("  PARADOX_LLM_MODEL      e.g. gemini-4-hydrogen")
        return 2

    client = get_llm_client()
    print(f"provider: {settings.llm_base_url}")
    print(f"model:    {settings.llm_model}")
    print(f"key:      set ({len(settings.llm_api_key)} chars)")

    started = time.perf_counter()
    try:
        data = client.complete_json(SYSTEM, SAMPLE, temperature=0.0)
    except LLMUnavailable as exc:
        print(f"FAIL (transport): {exc}")
        return 1
    except LLMValidationError as exc:
        print(f"FAIL (validation): {exc}")
        return 1
    elapsed = time.perf_counter() - started

    required = {"finding", "direction", "stated_limitation"}
    if isinstance(data, list) and data and isinstance(data[0], dict):
        print(f"note: provider returned an array of {len(data)} findings; checking the first")
        data = data[0]
    if not isinstance(data, dict) or not required.issubset(data):
        print(f"FAIL (shape): expected keys {sorted(required)}, got {type(data).__name__}")
        return 1

    print(f"elapsed:  {elapsed:.2f}s")
    print("validated JSON:")
    for key in sorted(required):
        value = str(data[key])
        print(f"  {key}: {value[:160]}")
    print("OK: provider path is working.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
