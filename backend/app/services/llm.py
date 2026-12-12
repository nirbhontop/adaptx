"""Optional OpenAI-compatible LLM provider.

The provider is disabled unless PARADOX_LLM_BASE_URL, PARADOX_LLM_API_KEY and
PARADOX_LLM_MODEL are set. All structured outputs are validated before use.
The default local pipeline does not call an external model and never invents a
source citation.
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import httpx

from ..config import settings

logger = logging.getLogger(__name__)


class LLMUnavailable(RuntimeError):
    pass


class LLMValidationError(RuntimeError):
    pass


def _extract_json(text: str) -> Any:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)

    def _normalize(value: Any) -> Any:
        # Some models wrap the requested object in a single-element list.
        if isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict):
            return value[0]
        return value

    try:
        return _normalize(json.loads(stripped))
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start >= 0 and end > start:
            try:
                return _normalize(json.loads(stripped[start : end + 1]))
            except json.JSONDecodeError as exc:
                raise LLMValidationError("Provider returned malformed JSON.") from exc
        raise LLMValidationError("Provider did not return JSON.")


class LLMClient:
    def __init__(self) -> None:
        self.base_url = settings.llm_base_url
        self.api_key = settings.llm_api_key
        self.model = settings.llm_model
        self.timeout = settings.llm_timeout_seconds

    @property
    def configured(self) -> bool:
        return settings.llm_configured

    def _client(self) -> httpx.Client:
        if not self.configured:
            raise LLMUnavailable("No LLM provider is configured.")
        return httpx.Client(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            timeout=self.timeout,
        )

    def complete(
        self,
        system: str,
        user: str,
        *,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens or settings.llm_max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        with self._client() as client:
            data = self._post_with_retry(client, payload)
        try:
            content = data["choices"][0]["message"].get("content")
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMValidationError(
                "Provider response did not match the chat-completions schema."
            ) from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMValidationError(
                "Provider returned an empty message. If this is a thinking model, "
                "raise PARADOX_LLM_MAX_TOKENS so reasoning does not consume the whole budget."
            )
        return content

    def _post_with_retry(
        self, client: httpx.Client, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """POST chat/completions with one JSON-mode fallback and one throttling retry."""
        attempt = 0
        while True:
            attempt += 1
            try:
                response = client.post("/chat/completions", json=payload)
            except httpx.HTTPError as exc:
                logger.warning("LLM provider connection failed: %s", exc)
                raise LLMUnavailable(f"LLM provider connection failed: {exc}") from exc

            if (
                response.status_code == 400
                and "response_format" in payload
                and "response_format" in response.text.lower()
            ):
                # Some OpenAI-compatible providers (including Gemini) reject
                # json_object mode. The prompt still demands JSON; parse defensively.
                logger.info("Provider rejected response_format; retrying without it.")
                payload = {k: v for k, v in payload.items() if k != "response_format"}
                continue

            if response.status_code in {429, 500, 502, 503, 504} and attempt <= 2:
                delay = 2.0
                retry_after = response.headers.get("retry-after")
                if retry_after:
                    try:
                        delay = min(float(retry_after), 10.0)
                    except ValueError:
                        pass
                logger.warning(
                    "Provider returned %s; retrying in %.1fs.", response.status_code, delay
                )
                time.sleep(delay)
                continue

            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                body = response.text[:300]
                logger.warning("LLM provider request failed: %s %s", exc, body)
                raise LLMUnavailable(
                    f"LLM provider request failed with status {response.status_code}."
                ) from exc

            try:
                return response.json()
            except json.JSONDecodeError as exc:
                raise LLMValidationError("Provider response was not JSON.") from exc

    def complete_json(self, system: str, user: str, *, temperature: float = 0.0) -> Any:
        content = self.complete(system, user, temperature=temperature, json_mode=True)
        return _extract_json(content)


def get_llm_client() -> LLMClient:
    return LLMClient()


LLM_EXTRACTION_SYSTEM = """You are a scientific evidence extraction component.
Return JSON only. Never invent paper titles, DOIs, quotations, numeric findings,
or causal relationships that are not explicitly supported by the supplied text.
Distinguish correlation/association from mechanism-based inference and causal
evidence. A generated inference must be labelled 'mechanism_inference' and
must not be presented as a finding of the source."""

LLM_ANALYSIS_SYSTEM = """You are a climate-adaptation research planner. Extract only
the intervention features clearly stated or reasonably implied by the user's
description. Return JSON only. Do not claim that a hypothesis is proven. Mark
uncertain fields with an empty list rather than inventing values."""
