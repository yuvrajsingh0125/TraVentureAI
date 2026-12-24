from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import secrets
from typing import Any, Dict, Optional, Tuple

from bson import ObjectId
from fastapi import HTTPException, Request
import jwt

import config

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


@dataclass
class AuthContext:
    user_id: str
    email: Optional[str] = None
    name: Optional[str] = None


def hash_password(password: str) -> str:
    """Hash a plaintext password using stdlib scrypt with a random 16-byte salt."""
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify plaintext password against stored scrypt hash in constant time."""
    if not isinstance(stored_hash, str) or not stored_hash.startswith("scrypt$"):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 3:
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False
    actual = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


def create_access_token(user_id: str, email: Optional[str] = None, name: Optional[str] = None) -> Tuple[str, int]:
    """Mint a short-lived HS256 JWT access token; fails closed if JWT_SECRET is missing."""
    secret = (config.JWT_SECRET or "").strip()
    if not secret:
        raise HTTPException(status_code=503, detail="Authentication service is not configured")

    now = datetime.now(timezone.utc)
    expires_seconds = config.JWT_ACCESS_EXPIRES_MINUTES * 60
    payload = {
        "sub": user_id,
        "id": user_id,
        "email": email,
        "name": name,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": now + timedelta(seconds=expires_seconds),
    }
    token = jwt.encode(payload, secret, algorithm="HS256")
    return token, expires_seconds


def mint_refresh_token() -> Tuple[str, str]:
    """Generate an opaque random refresh token and its SHA-256 hex digest."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of a refresh token for database storage/lookup."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def get_current_user(request: Request) -> AuthContext:
    """Authenticate caller via HS256 Bearer access JWT. Fails closed with 401."""
    auth_header = request.headers.get("authorization") or ""
    if not auth_header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")

    token = auth_header[7:].strip()
    secret = (config.JWT_SECRET or "").strip()
    if not token or not secret:
        raise HTTPException(status_code=401, detail="Invalid authentication credentials")

    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")

    user_id = str(payload.get("sub") or payload.get("id") or "").strip()
    if not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=401, detail="Invalid token claims")

    return AuthContext(
        user_id=user_id,
        email=payload.get("email"),
        name=payload.get("name"),
    )


def is_trip_owner(doc: Optional[Dict[str, Any]], auth: Optional[AuthContext]) -> bool:
    """Return True strictly when the trip document belongs to the authenticated user."""
    if not doc or not auth or not ObjectId.is_valid(auth.user_id):
        return False
    owner = doc.get("user_id")
    if owner is None:
        return False
    return str(owner) == auth.user_id
