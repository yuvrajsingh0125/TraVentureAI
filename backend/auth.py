from dataclasses import dataclass
import hmac
from typing import Any, Dict, Optional

from bson import ObjectId
from fastapi import HTTPException, Request
import jwt

import config

VALID_ROLES = {"user", "trip-manager", "admin", "superadmin"}


@dataclass
class AuthContext:
    user_id: str
    role: str
    email: Optional[str] = None


def get_current_user(request: Request) -> AuthContext:
    """
    Authenticate caller via trusted internal service headers (X-Internal-Secret)
    or Bearer HS256 JWT (Authorization: Bearer <token>). Fails closed with 401.
    """
    if "x-internal-secret" in request.headers:
        header_secret = request.headers.get("x-internal-secret", "")
        expected_secret = config.INTERNAL_SERVICE_SECRET or ""
        if not expected_secret or not hmac.compare_digest(header_secret, expected_secret):
            raise HTTPException(status_code=401, detail="Invalid internal service secret")

        user_id = (request.headers.get("x-user-id") or "").strip()
        role = (request.headers.get("x-user-role") or "").strip()
        if not ObjectId.is_valid(user_id) or role not in VALID_ROLES:
            raise HTTPException(status_code=401, detail="Invalid internal identity headers")

        email = (request.headers.get("x-user-email") or "").strip() or None
        return AuthContext(user_id=user_id, role=role, email=email)

    auth_header = request.headers.get("authorization") or ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        jwt_secret = config.JWT_SECRET or ""
        if not token or not jwt_secret:
            raise HTTPException(status_code=401, detail="Invalid authentication credentials")

        try:
            payload = jwt.decode(token, jwt_secret, algorithms=["HS256"])
        except jwt.PyJWTError:
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        user_id = str(payload.get("id") or payload.get("_id") or payload.get("sub") or "").strip()
        role = str(payload.get("role") or "").strip()
        if not ObjectId.is_valid(user_id) or role not in VALID_ROLES:
            raise HTTPException(status_code=401, detail="Invalid token claims")

        email = payload.get("email")
        return AuthContext(user_id=user_id, role=role, email=email)

    raise HTTPException(status_code=401, detail="Authentication required")


def can_read_trip(doc: Optional[Dict[str, Any]], auth: Optional[AuthContext]) -> bool:
    if not doc or not auth:
        return False
    if auth.role in ("admin", "superadmin"):
        return True
    if str(doc.get("createdBy")) == auth.user_id:
        return True
    if doc.get("status") == "published" and doc.get("isActive", True):
        return True
    return False


def can_write_trip(doc: Optional[Dict[str, Any]], auth: Optional[AuthContext]) -> bool:
    if not doc or not auth:
        return False
    if auth.role in ("admin", "superadmin"):
        return True
    is_owner = str(doc.get("createdBy")) == auth.user_id
    if auth.role == "trip-manager" and is_owner:
        return True
    if auth.role == "user" and is_owner and doc.get("status") == "draft":
        return True
    return False


def can_delete_trip(doc: Optional[Dict[str, Any]], auth: Optional[AuthContext]) -> bool:
    if not doc or not auth:
        return False
    if auth.role == "superadmin":
        return True
    is_owner = str(doc.get("createdBy")) == auth.user_id
    if auth.role in ("admin", "trip-manager") and is_owner and doc.get("status") != "published":
        return True
    if auth.role == "user" and is_owner and doc.get("status") == "draft":
        return True
    return False


def scoped_trip_filter(auth: AuthContext) -> Dict[str, Any]:
    if auth.role in ("admin", "superadmin"):
        return {}
    return {
        "$or": [
            {"createdBy": ObjectId(auth.user_id)},
            {"status": "published", "isActive": True},
        ]
    }
