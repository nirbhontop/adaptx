"""Environment auth: parsing, signed sessions, tamper/expiry and role gates."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from app.config import settings
from app.services.auth import (
    COOKIE_NAME,
    SessionUser,
    _b64decode,
    _b64encode,
    create_token,
    decode_token,
    parse_users,
    required_role,
    role_allows,
    verify_credentials,
)

SECRET = "test-secret-value"
USERS = json.dumps(
    [
        {
            "username": "viewer",
            "password": "viewer-pass",
            "role": "viewer",
            "display_name": "Viewer Person",
        },
        {
            "username": "analyst",
            "password": "analyst-pass",
            "role": "analyst",
        },
        {
            "username": "admin",
            "password": "admin-pass",
            "role": "admin",
        },
    ]
)


def _user(name: str) -> SessionUser:
    parsed = parse_users(USERS)
    roles = {"viewer": "viewer", "analyst": "analyst", "admin": "admin"}
    return SessionUser(
        username=name,
        role=roles[name],
        display_name=parsed[name]["display_name"],
    )


def test_parse_users_accepts_list_and_dict_forms():
    listed = parse_users(USERS)
    assert set(listed) == {"viewer", "analyst", "admin"}
    assert listed["viewer"]["role"] == "viewer"
    assert listed["analyst"]["display_name"] == "analyst"

    mapping = parse_users(
        json.dumps({"ada": {"password": "pw", "role": "admin", "display_name": "Ada"}})
    )
    assert mapping["ada"] == {"password": "pw", "role": "admin", "display_name": "Ada"}

    assert parse_users("not json") == {}
    assert parse_users('{"broken": {"password": "", "role": "admin"}}') == {}
    assert parse_users(json.dumps([{"username": "x", "password": "y", "role": "root"}])) == {}


def test_credentials_are_checked_against_environment_users():
    user = verify_credentials("viewer", "viewer-pass", USERS)
    assert user is not None and user.role == "viewer"
    assert verify_credentials("viewer", "wrong", USERS) is None
    assert verify_credentials("nobody", "viewer-pass", USERS) is None


def test_tokens_round_trip_and_reject_tampering():
    user = _user("analyst")
    token = create_token(user, ttl_seconds=3600, secret=SECRET)
    decoded = decode_token(token, secret=SECRET, users_raw=USERS)
    assert decoded is not None
    assert decoded.username == "analyst"
    assert decoded.role == "analyst"

    body, signature = token.rsplit(".", 1)
    forged = f"{body}.{signature[:-2]}AA"
    assert decode_token(forged, secret=SECRET, users_raw=USERS) is None
    assert decode_token(token, secret="other-secret", users_raw=USERS) is None
    assert decode_token("garbage", secret=SECRET, users_raw=USERS) is None


def test_expired_and_revoked_tokens_are_rejected():
    user = _user("viewer")

    payload = {
        "sub": user.username,
        "role": user.role,
        "name": user.display_name,
        "exp": int(time.time()) - 30,
    }
    body = _b64encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    signature = _b64encode(
        hmac.new(SECRET.encode(), body.encode("ascii"), hashlib.sha256).digest()
    )
    assert decode_token(f"{body}.{signature}", secret=SECRET, users_raw=USERS) is None

    valid = create_token(user, ttl_seconds=3600, secret=SECRET)
    without_user = json.dumps(
        [{"username": "admin", "password": "admin-pass", "role": "admin"}]
    )
    assert decode_token(valid, secret=SECRET, users_raw=without_user) is None

    changed_role = json.dumps(
        [{"username": "viewer", "password": "viewer-pass", "role": "analyst"}]
    )
    assert decode_token(valid, secret=SECRET, users_raw=changed_role) is None


def test_role_hierarchy_and_method_mapping():
    assert required_role("GET") == "viewer"
    assert required_role("HEAD") == "viewer"
    assert required_role("POST") == "analyst"
    assert required_role("PATCH") == "analyst"
    assert required_role("DELETE") == "admin"

    assert role_allows("admin", "admin")
    assert role_allows("admin", "analyst")
    assert role_allows("analyst", "analyst")
    assert role_allows("analyst", "viewer")
    assert not role_allows("viewer", "analyst")
    assert not role_allows("viewer", "admin")
    assert not role_allows(None, "viewer")


def _set_auth(enabled: bool, users: str, secret: str) -> None:
    object.__setattr__(settings, "auth_enabled", enabled)
    object.__setattr__(settings, "auth_users_json", users)
    object.__setattr__(settings, "session_secret", secret)
    object.__setattr__(settings, "cookie_secure", False)


def test_middleware_enforces_session_and_roles(client):
    original = (
        settings.auth_enabled,
        settings.auth_users_json,
        settings.session_secret,
        settings.cookie_secure,
    )
    client.post("/api/auth/logout")
    try:
        _set_auth(True, USERS, SECRET)

        assert client.get("/api/health").status_code == 200
        anonymous = client.get("/api/dashboard")
        assert anonymous.status_code == 401

        login = client.post(
            "/api/auth/login", json={"username": "viewer", "password": "viewer-pass"}
        )
        assert login.status_code == 200
        assert login.json()["user"]["role"] == "viewer"
        assert COOKIE_NAME in client.cookies

        me = client.get("/api/auth/me").json()
        assert me["auth_enabled"] is True
        assert me["permissions"]["can_read"] is True
        assert me["permissions"]["can_write"] is False

        assert client.get("/api/dashboard").status_code == 200
        assert client.post("/api/analyses", json={}).status_code == 403
        assert client.delete("/api/analyses/whatever").status_code == 403

        admin_login = client.post(
            "/api/auth/login", json={"username": "admin", "password": "admin-pass"}
        )
        assert admin_login.status_code == 200
        assert client.get("/api/auth/me").json()["permissions"]["can_delete"] is True
        assert client.delete("/api/analyses/does-not-exist").status_code == 404

        client.post("/api/auth/logout")
        assert client.get("/api/dashboard").status_code == 401

        bad = client.post(
            "/api/auth/login", json={"username": "admin", "password": "nope"}
        )
        assert bad.status_code == 401
    finally:
        client.post("/api/auth/logout")
        (
            object.__setattr__(settings, "auth_enabled", original[0]),
            object.__setattr__(settings, "auth_users_json", original[1]),
            object.__setattr__(settings, "session_secret", original[2]),
            object.__setattr__(settings, "cookie_secure", original[3]),
        )
