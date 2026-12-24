from datetime import datetime, timedelta, timezone
import re
from typing import Any, Dict

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pymongo.errors import DuplicateKeyError

import config
from backend.auth import (
    AuthContext,
    create_access_token,
    get_current_user,
    hash_password,
    hash_refresh_token,
    mint_refresh_token,
    verify_password,
)
from backend.schemas import (
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthTokenResponse,
    UserPublic,
)
from databases import refresh_tokens_collection, users_collection

router = APIRouter(prefix="/api/auth", tags=["auth"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(email: str) -> str:
    clean = (email or "").strip().lower()
    if not _EMAIL_RE.match(clean):
        raise HTTPException(status_code=400, detail="Valid email address is required")
    return clean


def _set_refresh_cookie(response: Response, raw_refresh_token: str) -> None:
    response.set_cookie(
        key=config.AUTH_COOKIE_NAME,
        value=raw_refresh_token,
        httponly=True,
        secure=config.AUTH_COOKIE_SECURE,
        samesite="lax",
        max_age=config.JWT_REFRESH_EXPIRES_DAYS * 24 * 60 * 60,
        path="/api/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=config.AUTH_COOKIE_NAME,
        path="/api/auth",
        httponly=True,
        secure=config.AUTH_COOKIE_SECURE,
        samesite="lax",
    )


def _issue_session_tokens(response: Response, user_doc: Dict[str, Any]) -> AuthTokenResponse:
    user_id = str(user_doc["_id"])
    email = user_doc["email"]
    name = user_doc.get("name")

    access_token, expires_in = create_access_token(user_id=user_id, email=email, name=name)
    raw_refresh, token_hash = mint_refresh_token()

    now = datetime.now(timezone.utc)
    refresh_tokens_collection.insert_one(
        {
            "userId": user_id,
            "tokenHash": token_hash,
            "createdAt": now,
            "expiresAt": now + timedelta(days=config.JWT_REFRESH_EXPIRES_DAYS),
            "revokedAt": None,
        }
    )
    _set_refresh_cookie(response, raw_refresh)

    return AuthTokenResponse(
        accessToken=access_token,
        expiresIn=expires_in,
        user=UserPublic(id=user_id, email=email, name=name),
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=201)
def register(payload: AuthRegisterRequest, response: Response):
    """Register a new standalone user account and start an authenticated session."""
    if not (config.JWT_SECRET or "").strip():
        raise HTTPException(status_code=503, detail="Authentication service is not configured")

    email = _normalize_email(payload.email)
    if not payload.password or not payload.password.strip():
        raise HTTPException(status_code=400, detail="Password cannot be blank")

    if users_collection.find_one({"email": email}, {"_id": 1}):
        raise HTTPException(status_code=409, detail="Email is already registered")

    now = datetime.now(timezone.utc)
    clean_name = payload.name.strip() if payload.name and payload.name.strip() else email.split("@", 1)[0]
    user_doc: Dict[str, Any] = {
        "email": email,
        "name": clean_name,
        "passwordHash": hash_password(payload.password),
        "createdAt": now,
        "updatedAt": now,
        "lastLoginAt": now,
    }
    try:
        res = users_collection.insert_one(user_doc)
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="Email is already registered") from exc

    user_doc["_id"] = res.inserted_id
    return _issue_session_tokens(response, user_doc)


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: AuthLoginRequest, response: Response):
    """Authenticate an existing user with email and password."""
    if not (config.JWT_SECRET or "").strip():
        raise HTTPException(status_code=503, detail="Authentication service is not configured")

    email = _normalize_email(payload.email)
    user_doc = users_collection.find_one({"email": email})
    if not user_doc or not verify_password(payload.password, user_doc.get("passwordHash", "")):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    now = datetime.now(timezone.utc)
    users_collection.update_one(
        {"_id": user_doc["_id"]},
        {"$set": {"lastLoginAt": now, "updatedAt": now}},
    )
    return _issue_session_tokens(response, user_doc)


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_session(request: Request, response: Response):
    """Rotate HttpOnly refresh token cookie and mint a fresh access JWT."""
    if not (config.JWT_SECRET or "").strip():
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Invalid authentication credentials")

    raw_token = (request.cookies.get(config.AUTH_COOKIE_NAME) or "").strip()
    if not raw_token:
        raise HTTPException(status_code=401, detail="Refresh token missing")

    token_hash = hash_refresh_token(raw_token)
    now = datetime.now(timezone.utc)
    existing = refresh_tokens_collection.find_one({"tokenHash": token_hash})
    if not existing:
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    # Detect reuse of a previously rotated/revoked token and revoke the user's active tokens
    if existing.get("revokedAt") is not None:
        refresh_tokens_collection.update_many(
            {"userId": existing.get("userId"), "revokedAt": None},
            {"$set": {"revokedAt": now}},
        )
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Refresh token revoked")

    expires_at = existing.get("expiresAt")
    if isinstance(expires_at, datetime):
        exp_utc = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
        if exp_utc <= now:
            refresh_tokens_collection.update_one(
                {"tokenHash": token_hash},
                {"$set": {"revokedAt": now}},
            )
            _clear_refresh_cookie(response)
            raise HTTPException(status_code=401, detail="Refresh token expired")

    user_id = str(existing.get("userId") or "")
    if not ObjectId.is_valid(user_id):
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Invalid refresh token owner")

    user_doc = users_collection.find_one({"_id": ObjectId(user_id)})
    if not user_doc:
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="User not found")

    # Atomically consume old refresh token before issuing rotated replacement
    consume_res = refresh_tokens_collection.update_one(
        {"tokenHash": token_hash, "revokedAt": None},
        {"$set": {"revokedAt": now}},
    )
    if consume_res.matched_count == 0:
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Refresh token already used")

    return _issue_session_tokens(response, user_doc)


@router.post("/logout")
def logout(request: Request, response: Response):
    """Revoke current refresh cookie (if present) and clear it."""
    raw_token = (request.cookies.get(config.AUTH_COOKIE_NAME) or "").strip()
    if raw_token:
        refresh_tokens_collection.update_one(
            {"tokenHash": hash_refresh_token(raw_token), "revokedAt": None},
            {"$set": {"revokedAt": datetime.now(timezone.utc)}},
        )
    _clear_refresh_cookie(response)
    return {"status": "ok"}


@router.get("/me", response_model=UserPublic)
def get_me(auth: AuthContext = Depends(get_current_user)):
    """Return the currently authenticated user profile."""
    user_doc = users_collection.find_one({"_id": ObjectId(auth.user_id)})
    if not user_doc:
        raise HTTPException(status_code=401, detail="User not found")
    return UserPublic(
        id=str(user_doc["_id"]),
        email=user_doc["email"],
        name=user_doc.get("name"),
    )
