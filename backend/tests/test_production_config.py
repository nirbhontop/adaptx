"""Production startup safety checks."""
from __future__ import annotations

from types import SimpleNamespace

from app.main import _production_config_errors


def _config(**overrides):
    base = {
        "environment": "production",
        "auth_enabled": True,
        "session_secret": "x" * 48,
        "cookie_secure": True,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_development_config_needs_no_production_guards():
    assert _production_config_errors(_config(environment="development")) == []


def test_production_requires_auth_and_secure_cookies():
    errors = _production_config_errors(
        _config(auth_enabled=False, cookie_secure=False, session_secret="")
    )
    joined = " ".join(errors)
    assert "PARADOX_AUTH_ENABLED" in joined
    assert "PARADOX_COOKIE_SECURE" in joined
    assert "PARADOX_SESSION_SECRET" in joined


def test_production_accepts_complete_auth_configuration():
    assert _production_config_errors(_config()) == []


def test_production_rejects_short_session_secret():
    errors = _production_config_errors(_config(session_secret="short"))
    assert len(errors) == 1
    assert "PARADOX_SESSION_SECRET" in errors[0]
