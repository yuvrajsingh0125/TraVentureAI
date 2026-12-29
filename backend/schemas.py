from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any


class UserPublic(BaseModel):
    id: str
    email: str
    name: Optional[str] = None


class AuthRegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    name: Optional[str] = Field(None, max_length=100)


class AuthLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class AuthTokenResponse(BaseModel):
    accessToken: str
    tokenType: str = "bearer"
    expiresIn: int
    user: UserPublic


class ChatMessage(BaseModel):
    role: str
    content: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_call_id: Optional[str] = None


class UserLocation(BaseModel):
    lat: float = Field(..., description="Browser geolocation latitude")
    lng: float = Field(..., description="Browser geolocation longitude")
    accuracy: Optional[float] = Field(None, description="Optional accuracy radius in meters")


class ChatRequest(BaseModel):
    messages: List[ChatMessage] = Field(..., description="List of messages in conversation history")
    trip_id: Optional[str] = Field(None, description="Optional active trip ID for contextual retrieval/mutations")
    user_location: Optional[UserLocation] = Field(None, description="Optional opt-in browser GPS coordinates")


class ChatResponse(BaseModel):
    role: str = "assistant"
    content: str
    active_trip_id: Optional[str] = Field(
        None,
        description="Trip ID created, retrieved, or updated during this chat turn",
    )


class TripDeleteResponse(BaseModel):
    status: str = Field(default="ok", description="Status confirmation string")
    message: str = Field(..., description="Human-readable status description")
    deleted_id: str = Field(..., description="The deleted trip ID")


class SessionModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., description="Unique session ID string")
    userId: Optional[str] = Field(None, description="Authenticated owner user ID")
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
    trip_id: Optional[str] = Field(None, description="Optional trip ID to persist resolved coordinates back to MongoDB")


class GeocodeBatchResponse(BaseModel):
    results: Dict[str, Optional[GeocodeResult]] = Field(..., description="Mapping of place names to coordinates")
    destination_coords: Optional[GeocodeResult] = Field(None, description="Coordinates for the central destination")


class ActivityItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    place: str = Field(..., min_length=1, description="Place or attraction name")
    time: Optional[str] = None
    type: Optional[str] = None
    reason: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    geocodeSource: Optional[str] = None


class StopItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    place: str = Field(..., min_length=1, description="Stop or dining venue name")
    time: Optional[str] = None
    type: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    geocodeSource: Optional[str] = None


class DayPlanItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    dayNumber: int = Field(..., ge=1, description="1-based day number")
    dayType: Optional[str] = None
    hubArea: Optional[str] = None
    estimatedTravelKm: Optional[float] = None
    dayRole: Optional[str] = None
    activities: List[ActivityItem] = Field(default_factory=list)
    stops: List[StopItem] = Field(default_factory=list)


class BudgetCategoryItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    category: str
    estimatedAmount: str
    percentage: Optional[float] = None
    notes: Optional[str] = None


class BudgetBreakdown(BaseModel):
    model_config = ConfigDict(extra="allow")
    currency: Optional[str] = None
    totalEstimate: Optional[str] = None
    summary: Optional[str] = None
    categories: List[BudgetCategoryItem] = Field(default_factory=list)


class DiningOptionItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: str
    area: Optional[str] = None
    dayNumbers: List[int] = Field(default_factory=list)
    cuisine: Optional[str] = None
    priceLevel: Optional[str] = None
    rating: Optional[float] = None
    address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    googleMapsUrl: Optional[str] = None


class StayHotelItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: str
    rating: Optional[float] = None
    priceLevel: Optional[str] = None
    address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    googleMapsUrl: Optional[str] = None


class RecommendedStayHub(BaseModel):
    model_config = ConfigDict(extra="allow")
    hubArea: str
    dayNumbers: List[int] = Field(default_factory=list)
    nightsLabel: Optional[str] = None
    distanceFromPreviousKm: Optional[float] = None
    reason: Optional[str] = None
    centerLat: Optional[float] = None
    centerLng: Optional[float] = None
    hotels: List[StayHotelItem] = Field(default_factory=list)


class RouteOverview(BaseModel):
    model_config = ConfigDict(extra="allow")
    startHub: Optional[str] = None
    endHub: Optional[str] = None
    originCoords: Optional[GeocodeResult] = None
    returnDistanceKm: Optional[float] = None
    returnGuidance: Optional[str] = None


class TripPlanUpdateRequest(BaseModel):
    tripPlan: List[DayPlanItem] = Field(..., description="Updated full day-by-day tripPlan array")




