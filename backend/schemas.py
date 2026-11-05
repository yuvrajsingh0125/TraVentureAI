from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any


class ChatMessage(BaseModel):
    role: str
    content: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_call_id: Optional[str] = None


class ChatRequest(BaseModel):
    messages: List[ChatMessage] = Field(..., description="List of messages in conversation history")
    trip_id: Optional[str] = Field(None, description="Optional active trip ID for contextual retrieval/mutations")


class ChatResponse(BaseModel):
    role: str = "assistant"
    content: str


class TripDeleteResponse(BaseModel):
    status: str = Field(default="ok", description="Status confirmation string")
    message: str = Field(..., description="Human-readable status description")
    deleted_id: str = Field(..., description="The deleted trip ID")

