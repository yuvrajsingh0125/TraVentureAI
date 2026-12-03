from fastapi import APIRouter
from backend.schemas import ChatRequest, ChatResponse
from ai_agent import (
    agentic_task,
    set_active_user_location,
    reset_active_user_location,
    set_active_turn_trip_id,
    reset_active_turn_trip_id,
    get_active_turn_trip_id,
)

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat_endpoint(request: ChatRequest):
    """
    Synchronous chat endpoint executing the Traventure agent loop.
    FastAPI runs standard def handlers in its background threadpool.
    """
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
    loc_token = set_active_user_location(loc_dict)
    trip_token = set_active_turn_trip_id(None)
    resolved_trip_id = None
    try:
        result = agentic_task(messages_payload)
        resolved_trip_id = get_active_turn_trip_id()
    finally:
        reset_active_turn_trip_id(trip_token)
        reset_active_user_location(loc_token)

    return ChatResponse(
        role="assistant",
        content=result.get("text", ""),
        active_trip_id=resolved_trip_id,
    )
