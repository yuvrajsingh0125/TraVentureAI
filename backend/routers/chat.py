from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from backend.auth import AuthContext, can_read_trip, get_current_user
from backend.mongo_writes import canonical_update_one
from backend.schemas import ChatRequest, ChatResponse
from databases import itineraries_collection
from ai_agent import (
    agentic_task,
    set_active_auth_context,
    reset_active_auth_context,
    set_active_user_location,
    reset_active_user_location,
    set_active_turn_trip_id,
    reset_active_turn_trip_id,
    get_active_turn_trip_id,
)

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat_endpoint(request: ChatRequest, auth: AuthContext = Depends(get_current_user)):
    """
    Synchronous chat endpoint executing the Traventure agent loop.
    FastAPI runs standard def handlers in its background threadpool.
    """
    if request.trip_id:
        if not ObjectId.is_valid(request.trip_id):
            raise HTTPException(status_code=400, detail="Invalid trip_id format")
        trip_doc = itineraries_collection.find_one({"_id": ObjectId(request.trip_id)})
        if not trip_doc:
            raise HTTPException(status_code=404, detail="Trip not found")
        if not can_read_trip(trip_doc, auth):
            raise HTTPException(status_code=403, detail="Permission denied")

    messages_payload = [m.model_dump(exclude_none=True) for m in request.messages]

    # Attach optional active trip and browser location cues to the latest user message
    context_cues = []
    if request.trip_id:
        context_cues.append(f"[Active Trip Context: trip_id={request.trip_id}]")
    if request.user_location:
        context_cues.append(
            f"[User Current Location: lat={request.user_location.lat}, lng={request.user_location.lng}]"
        )

    if context_cues and messages_payload:
        for idx in range(len(messages_payload) - 1, -1, -1):
            if messages_payload[idx].get("role") == "user":
                content = messages_payload[idx].get("content") or ""
                for cue in context_cues:
                    if cue not in content:
                        content = f"{content}\n\n{cue}" if content else cue
                messages_payload[idx]["content"] = content
                break

    loc_dict = request.user_location.model_dump(exclude_none=True) if request.user_location else None
    auth_token = set_active_auth_context(auth)
    loc_token = set_active_user_location(loc_dict)
    trip_token = set_active_turn_trip_id(None)
    resolved_trip_id = None
    try:
        result = agentic_task(messages_payload)
        resolved_trip_id = get_active_turn_trip_id()
    except HTTPException:
        raise
    except Exception as exc:
        failed_trip_id = get_active_turn_trip_id()
        if failed_trip_id and ObjectId.is_valid(str(failed_trip_id)):
            try:
                canonical_update_one(
                    itineraries_collection,
                    {"_id": ObjectId(str(failed_trip_id)), "aiGenerationStatus": "planning"},
                    set_fields={"aiGenerationStatus": "failed"},
                )
            except Exception:
                pass
        raise HTTPException(status_code=500, detail="Chat processing failed") from exc
    finally:
        reset_active_turn_trip_id(trip_token)
        reset_active_user_location(loc_token)
        reset_active_auth_context(auth_token)

    return ChatResponse(
        role="assistant",
        content=result.get("text", ""),
        active_trip_id=resolved_trip_id,
    )
