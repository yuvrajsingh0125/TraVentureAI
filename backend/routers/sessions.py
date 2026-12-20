from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from backend.auth import AuthContext, get_current_user
from backend.schemas import SessionModel, SessionDeleteResponse
from databases import sessions_collection

router = APIRouter(prefix="/api/sessions", tags=["sessions"])

# Ensure idempotent indexes on session fields
try:
    sessions_collection.create_index("id", unique=True)
    sessions_collection.create_index([("userId", 1), ("updatedAt", -1)])
except Exception:
    pass


@router.get("", response_model=List[SessionModel])
def list_sessions(auth: AuthContext = Depends(get_current_user)):
    """
    List all travel planning sessions owned by the authenticated user, sorted by updatedAt descending.
    Excludes MongoDB internal '_id'.
    """
    cursor = sessions_collection.find({"userId": auth.user_id}, {"_id": 0}).sort("updatedAt", -1)
    return [SessionModel(**doc) for doc in cursor]


@router.get("/{session_id}", response_model=SessionModel)
def get_session(session_id: str, auth: AuthContext = Depends(get_current_user)):
    """
    Retrieve a single session owned by the authenticated user by its string ID.
    Raises 404 if not found.
    """
    doc = sessions_collection.find_one({"id": session_id, "userId": auth.user_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionModel(**doc)


@router.post("", response_model=SessionModel)
def save_session(session: SessionModel, auth: AuthContext = Depends(get_current_user)):
    """
    Upsert a session document scoped to the authenticated user.
    Rejects attempts to overwrite a session owned by a different user with 403.
    """
    if not session.id or not session.id.strip():
        raise HTTPException(status_code=400, detail="Session id cannot be empty")

    existing = sessions_collection.find_one({"id": session.id}, {"_id": 0, "userId": 1})
    if existing and existing.get("userId") and existing.get("userId") != auth.user_id:
        raise HTTPException(status_code=403, detail="Permission denied")

    payload = session.model_dump()
    payload["userId"] = auth.user_id
    now_iso = datetime.now(timezone.utc).isoformat()
    if not payload.get("createdAt"):
        payload["createdAt"] = now_iso
    if not payload.get("updatedAt"):
        payload["updatedAt"] = now_iso

    sessions_collection.update_one(
        {"id": session.id, "userId": auth.user_id},
        {"$set": payload},
        upsert=True
    )
    return SessionModel(**payload)


@router.delete("/{session_id}", response_model=SessionDeleteResponse)
def delete_session(session_id: str, auth: AuthContext = Depends(get_current_user)):
    """
    Delete a session owned by the authenticated user by its string ID.
    Raises 404 if deleted_count == 0.
    """
    result = sessions_collection.delete_one({"id": session_id, "userId": auth.user_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Session not found")

    return SessionDeleteResponse(
        status="ok",
        message=f"Session {session_id} deleted successfully",
        deleted_id=session_id
    )
