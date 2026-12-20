from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, HTTPException
from backend.schemas import SessionModel, SessionDeleteResponse
from databases import sessions_collection

router = APIRouter(prefix="/api/sessions", tags=["sessions"])

# Ensure idempotent unique index on session 'id' field
try:
    sessions_collection.create_index("id", unique=True)
except Exception:
    pass


@router.get("", response_model=List[SessionModel])
def list_sessions():
    """
    List all travel planning sessions, sorted by updatedAt descending.
    Excludes MongoDB internal '_id'.
    """
    cursor = sessions_collection.find({}, {"_id": 0}).sort("updatedAt", -1)
    return [SessionModel(**doc) for doc in cursor]


@router.get("/{session_id}", response_model=SessionModel)
def get_session(session_id: str):
    """
    Retrieve a single session by its string ID.
    Raises 404 if not found.
    """
    doc = sessions_collection.find_one({"id": session_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionModel(**doc)


@router.post("", response_model=SessionModel)
def save_session(session: SessionModel):
    """
    Upsert a session document into MongoDB Atlas.
    Creates new session or replaces existing fields.
    """
    if not session.id or not session.id.strip():
        raise HTTPException(status_code=400, detail="Session id cannot be empty")

    payload = session.model_dump()
    now_iso = datetime.now(timezone.utc).isoformat()
    if not payload.get("createdAt"):
        payload["createdAt"] = now_iso
    if not payload.get("updatedAt"):
        payload["updatedAt"] = now_iso

    sessions_collection.update_one(
        {"id": session.id},
        {"$set": payload},
        upsert=True
    )
    return SessionModel(**payload)


@router.delete("/{session_id}", response_model=SessionDeleteResponse)
def delete_session(session_id: str):
    """
    Delete a session by its string ID.
    Raises 404 if deleted_count == 0.
    """
    result = sessions_collection.delete_one({"id": session_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Session not found")

    return SessionDeleteResponse(
        status="ok",
        message=f"Session {session_id} deleted successfully",
        deleted_id=session_id
    )
