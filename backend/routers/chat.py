from fastapi import APIRouter
from backend.schemas import ChatRequest, ChatResponse
from ai_agent import agentic_task

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat_endpoint(request: ChatRequest):
    """
    Synchronous chat endpoint executing the Traventure agent loop.
    FastAPI runs standard def handlers in its background threadpool.
    """
    messages_payload = [m.model_dump(exclude_none=True) for m in request.messages]
    
    # If the client provides an active trip_id, attach contextual cue to last user message
    if request.trip_id and messages_payload:
        for idx in range(len(messages_payload) - 1, -1, -1):
            if messages_payload[idx].get("role") == "user":
                content = messages_payload[idx].get("content") or ""
                context_tag = f"\n\n[Active Trip Context: trip_id={request.trip_id}]"
                if context_tag not in content:
                    messages_payload[idx]["content"] = content + context_tag
                break

    result = agentic_task(messages_payload)
    return ChatResponse(
        role="assistant",
        content=result.get("text", "")
    )

