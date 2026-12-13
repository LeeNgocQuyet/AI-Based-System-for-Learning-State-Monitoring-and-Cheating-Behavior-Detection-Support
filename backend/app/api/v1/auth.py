from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Header, Response, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import require_user
from app.core.security import create_user_access_token
from app.db.session import get_db
from app.models import User
from app.schemas.auth import AuthTokenOut, LoginRequest, RegisterRequest, UserOut, UserResponse
from app.services.auth_service import (
    authenticate_user,
    issue_refresh_token,
    register_learner,
    revoke_refresh_token,
    rotate_refresh_token,
)
from app.services.session_service import as_utc

router = APIRouter(prefix="/auth", tags=["Auth"])

REFRESH_COOKIE_NAME = "refresh_token"


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        user_id=user.user_id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        status=user.status,
        created_at=as_utc(user.created_at),
    )


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    is_prod = settings.environment.lower() in {"production", "prod"}
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        path=f"{settings.api_prefix}/auth",
        max_age=settings.refresh_token_days * 86400,
    )


def _clear_refresh_cookie(response: Response) -> None:
    is_prod = settings.environment.lower() in {"production", "prod"}
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        path=f"{settings.api_prefix}/auth",
    )


def _build_token_response(user: User) -> AuthTokenOut:
    return AuthTokenOut(
        access_token=create_user_access_token(user.user_id),
        token_type="bearer",
        expires_in=settings.access_token_minutes * 60,
        user=_to_user_out(user),
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED, summary="Register a learner account")
def register(payload: RegisterRequest, db: Annotated[Session, Depends(get_db)]):
    user = register_learner(db, payload)
    return {"data": _to_user_out(user)}


@router.post("/login", response_model=AuthTokenOut, summary="Authenticate with email and password")
def login(
    payload: LoginRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user_agent: Annotated[str | None, Header()] = None,
):
    user = authenticate_user(db, payload.email, payload.password)
    refresh_raw = issue_refresh_token(db, user, user_agent=user_agent)
    _set_refresh_cookie(response, refresh_raw)
    return _build_token_response(user)


@router.get("/me", response_model=UserResponse, summary="Get current authenticated user profile")
def get_me(current_user: Annotated[User, Depends(require_user)]):
    return {"data": _to_user_out(current_user)}


@router.post("/refresh", response_model=AuthTokenOut, summary="Rotate refresh cookie and issue a new access token")
def refresh_access_token(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
    user_agent: Annotated[str | None, Header()] = None,
):
    user, new_refresh_raw = rotate_refresh_token(db, refresh_token, user_agent=user_agent)
    _set_refresh_cookie(response, new_refresh_raw)
    return _build_token_response(user)


@router.post("/logout", summary="Revoke refresh token and clear auth cookie")
def logout(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    _current_user: Annotated[User, Depends(require_user)],
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
):
    revoke_refresh_token(db, refresh_token)
    _clear_refresh_cookie(response)
    return {"status": "ok"}
