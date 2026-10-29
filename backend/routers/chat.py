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
    result = agentic_task(messages_payload)
    return ChatResponse(
        role="assistant",
        content=result.get("text", "")
    )

