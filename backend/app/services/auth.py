"""Environment-driven authentication and role enforcement.

Users are configured only through ``PARADOX_AUTH_USERS`` (JSON) and sessions are
signed HttpOnly cookies. There is no user table and no registration endpoint.
When authentication is disabled the application behaves exactly as before, so
local demonstration and tests need no credentials.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Response

from ..config import settings
from ..schemas import AuthMeResponse, AuthUser
from ..schemas import LoginRequest

logger = logging.getLogger(__name__)

COOKIE_NAME = "adaptx_session"
ROLE_LEVEL = {"viewer": 1, "analyst": 2, "admin": 3}
PUBLIC_API_PATHS = {
    "/api/health",
    "/api/auth/login",
    "/api/auth/me",
    "/api/auth/logout",
}

_ephemeral_secret: bytes | None = None


@dataclass(frozen=True)
class SessionUser:
    username: str
    role: str
    display_name: str

    def to_schema(self) -> AuthUser:
        return AuthUser(
            username=self.username,
            role=self.role,  # type: ignore[arg-type]
            display_name=self.display_name,
        )


def _secret() -> bytes:
    global _ephemeral_secret
    configured = settings.session_secret.strip()
    if configured:
        return configured.encode("utf-8")
    if _ephemeral_secret is None:
        _ephemeral_secret = secrets.token_bytes(32)
        logger.warning(
            "PARADOX_SESSION_SECRET is not set; using an ephemeral signing key. "
            "Sessions will not survive a restart. Set the secret in production."
        )
    return _ephemeral_secret


def _key(secret: str | None) -> bytes:
    return secret.encode("utf-8") if secret else _secret()


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def parse_users(raw: str | None = None) -> dict[str, dict[str, Any]]:
    payload = settings.auth_users_json if raw is None else raw
    if not payload.strip():
        return {}
    try:
        parsed = json.loads(payload)
    except json.JSONDecodeError:
        logger.error("PARADOX_AUTH_USERS is not valid JSON; no users are available.")
        return {}
    entries: list[dict[str, Any]]
    if isinstance(parsed, dict):
        entries = [
            {"username": username, **(value if isinstance(value, dict) else {})}
            for username, value in parsed.items()
        ]
    elif isinstance(parsed, list):
        entries = [item for item in parsed if isinstance(item, dict)]
    else:
        return {}
    users: dict[str, dict[str, Any]] = {}
    for entry in entries:
        username = str(entry.get("username", "")).strip()
        password = str(entry.get("password", ""))
        role = str(entry.get("role", "viewer")).strip().lower()
        if not username or not password or role not in ROLE_LEVEL:
            continue
        users[username] = {
            "password": password,
            "role": role,
            "display_name": str(entry.get("display_name") or username),
        }
    return users


def verify_credentials(
    username: str, password: str, users_raw: str | None = None
) -> SessionUser | None:
    entry = parse_users(users_raw).get(username.strip())
    if entry is None:
        return None
    if not hmac.compare_digest(entry["password"].encode(), password.encode()):
        return None
    return SessionUser(
        username=username.strip(),
        role=entry["role"],
        display_name=entry["display_name"],
    )


def create_token(
    user: SessionUser, ttl_seconds: int | None = None, secret: str | None = None
) -> str:
    ttl = ttl_seconds if ttl_seconds is not None else settings.session_ttl_hours * 3600
    payload = {
        "sub": user.username,
        "role": user.role,
        "name": user.display_name,
        "exp": int(time.time()) + max(60, ttl),
    }
    body = _b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signature = _b64encode(
        hmac.new(_key(secret), body.encode("ascii"), hashlib.sha256).digest()
    )
    return f"{body}.{signature}"


def decode_token(
    token: str | None, secret: str | None = None, users_raw: str | None = None
) -> SessionUser | None:
    if not token or "." not in token:
        return None
    body, signature = token.rsplit(".", 1)
    expected = _b64encode(
        hmac.new(_key(secret), body.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(_b64decode(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    username = str(payload.get("sub", ""))
    role = str(payload.get("role", ""))
    if role not in ROLE_LEVEL:
        return None
    # A user removed from the environment loses access immediately, even with a
    # validly signed cookie.
    entry = parse_users(users_raw).get(username)
    if entry is None or entry["role"] != role:
        return None
    return SessionUser(
        username=username,
        role=role,
        display_name=str(payload.get("name") or entry["display_name"]),
    )


def required_role(method: str) -> str:
    if method in {"GET", "HEAD", "OPTIONS"}:
        return "viewer"
    if method == "DELETE":
        return "admin"
    return "analyst"


def role_allows(role: str | None, required: str) -> bool:
    if role is None:
        return False
    return ROLE_LEVEL.get(role, 0) >= ROLE_LEVEL.get(required, 99)


def permissions_for(role: str | None) -> dict[str, bool]:
    return {
        "can_read": role is not None,
        "can_write": role_allows(role, "analyst"),
        "can_delete": role_allows(role, "admin"),
        "can_manage": role_allows(role, "admin"),
    }


def me_response(user: SessionUser | None) -> AuthMeResponse:
    if not settings.auth_enabled:
        return AuthMeResponse(
            auth_enabled=False,
            user=None,
            permissions=permissions_for("admin"),
        )
    return AuthMeResponse(
        auth_enabled=True,
        user=user.to_schema() if user else None,
        permissions=permissions_for(user.role if user else None),
    )


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


def login(payload: LoginRequest) -> SessionUser:
    user = verify_credentials(payload.username, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    return user
