from pydantic import BaseModel, Field, ConfigDict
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


class SessionModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., description="Unique session ID string")
    title: str = Field(default="New Trip Plan", description="Session title")
    messages: List[ChatMessage] = Field(default_factory=list, description="List of chat messages in this session")
    activeTripId: Optional[str] = Field(None, description="Optional active trip ID reference")
    createdAt: Optional[str] = Field(None, description="ISO timestamp of session creation")
    updatedAt: Optional[str] = Field(None, description="ISO timestamp of last session update")


class SessionDeleteResponse(BaseModel):
    status: str = Field(default="ok", description="Status confirmation string")
    message: str = Field(..., description="Human-readable status description")
    deleted_id: str = Field(..., description="The deleted session ID")


class GeocodeResult(BaseModel):
    lat: float = Field(..., description="Latitude coordinate")
    lng: float = Field(..., description="Longitude coordinate")
    name: Optional[str] = Field(None, description="Matched display name or formatted address")
    source: str = Field(default="nominatim", description="Resolution source (nominatim, open-meteo, destination_approx)")


class GeocodeBatchRequest(BaseModel):
    places: List[str] = Field(..., description="List of place or attraction names to geocode")
    destination: Optional[str] = Field(None, description="Optional city or destination area context")


class GeocodeBatchResponse(BaseModel):
    results: Dict[str, Optional[GeocodeResult]] = Field(..., description="Mapping of place names to coordinates")
    destination_coords: Optional[GeocodeResult] = Field(None, description="Coordinates for the central destination")



