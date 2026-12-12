"""Authentication endpoints. Sessions are signed HttpOnly cookies."""
from __future__ import annotations

from fastapi import APIRouter, Request, Response

from ..config import settings
from ..schemas import AuthMeResponse, LoginRequest
from ..services.auth import (
    COOKIE_NAME,
    clear_session_cookie,
    create_token,
    decode_token,
    login,
    me_response,
    set_session_cookie,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/me", response_model=AuthMeResponse)
def current_user(request: Request) -> AuthMeResponse:
    user = decode_token(request.cookies.get(COOKIE_NAME)) if settings.auth_enabled else None
    return me_response(user)


@router.post("/login", response_model=AuthMeResponse)
def sign_in(payload: LoginRequest, response: Response) -> AuthMeResponse:
    if not settings.auth_enabled:
        return me_response(None)
    user = login(payload)
    set_session_cookie(response, create_token(user))
    return me_response(user)


@router.post("/logout", response_model=AuthMeResponse)
def sign_out(response: Response) -> AuthMeResponse:
    clear_session_cookie(response)
    return me_response(None)
