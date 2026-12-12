"""Provider-client behavior: JSON-mode fallback, throttling retry, empty output."""
from __future__ import annotations

import json

import httpx
import pytest

from app.services import llm as llm_module
from app.services.llm import LLMClient, LLMValidationError


def _ok(content: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": content}}]},
    )


def _client_with(handler) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://provider.test/v1",
    )


def test_json_mode_falls_back_when_provider_rejects_response_format() -> None:
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        seen.append(payload)
        if "response_format" in payload:
            return httpx.Response(
                400, json={"error": "response_format is not supported"}
            )
        return _ok('{"finding": "reduced yield", "direction": "decrease"}')

    client = LLMClient()
    data = client._post_with_retry(
        _client_with(handler),
        {"model": "m", "messages": [], "response_format": {"type": "json_object"}},
    )

    assert len(seen) == 2
    assert "response_format" in seen[0]
    assert "response_format" not in seen[1]
    assert data["choices"][0]["message"]["content"]


def test_throttled_request_retries_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm_module.time, "sleep", lambda _seconds: None)
    calls = {"count": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(429, headers={"retry-after": "0"}, text="limited")
        return _ok("ok")

    client = LLMClient()
    data = client._post_with_retry(
        _client_with(handler), {"model": "m", "messages": []}
    )

    assert calls["count"] == 2
    assert data["choices"][0]["message"]["content"] == "ok"


def test_empty_content_raises_validation_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": None}}]})

    client = LLMClient()
    monkeypatch.setattr(client, "_client", lambda: _client_with(handler))

    with pytest.raises(LLMValidationError, match="empty message"):
        client.complete("system", "user", json_mode=True)


def test_single_element_array_is_unwrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    wrapped = '[{"finding": "reduced yield", "direction": "decrease", "stated_limitation": "x"}]'

    def handler(_request: httpx.Request) -> httpx.Response:
        return _ok(wrapped)

    client = LLMClient()
    monkeypatch.setattr(client, "_client", lambda: _client_with(handler))

    data = client.complete_json("system", "user")
    assert isinstance(data, dict)
    assert data["direction"] == "decrease"
