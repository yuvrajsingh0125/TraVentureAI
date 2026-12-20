from typing import Any, Dict, Optional, Union
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.auth import AuthContext, get_current_user
from providers.maps import compute_route, normalize_travel_mode, search_places
from providers.weather import get_weather_data

router = APIRouter(prefix="/api/providers", tags=["providers"])

WaypointInput = Union[str, Dict[str, Any]]


class DirectionsRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")

    origin: Optional[WaypointInput] = Field(None, alias="from")
    destination: Optional[WaypointInput] = Field(None, alias="to")
    mode: Optional[str] = Field(default="DRIVE")

    @model_validator(mode="after")
    def _validate_endpoints(self):
        if self.origin is None or self.destination is None:
            raise ValueError("Both 'origin'/'from' and 'destination'/'to' are required")
        return self


def _normalize_waypoint(point: WaypointInput) -> Union[str, Dict[str, float]]:
    if isinstance(point, dict):
        if "lat" in point and "lng" in point:
            try:
                return {"latitude": float(point["lat"]), "longitude": float(point["lng"])}
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=400, detail="Invalid lat/lng coordinates") from exc
        if "latitude" in point and "longitude" in point:
            try:
                return {"latitude": float(point["latitude"]), "longitude": float(point["longitude"])}
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=400, detail="Invalid latitude/longitude coordinates") from exc
        raise HTTPException(status_code=400, detail="Coordinate waypoint must provide lat/lng or latitude/longitude")

    if isinstance(point, str):
        text = point.strip()
        if not text:
            raise HTTPException(status_code=400, detail="Waypoint string cannot be empty")
        return text

    raise HTTPException(status_code=400, detail="Invalid waypoint format")


def _raise_if_provider_error(res: Any) -> None:
    if isinstance(res, dict) and "error" in res:
        msg = str(res["error"])
        lower = msg.lower()
        if "not configured" in lower:
            raise HTTPException(status_code=503, detail=msg)
        if "must be a non-empty string" in lower or "invalid" in lower:
            raise HTTPException(status_code=400, detail=msg)
        raise HTTPException(status_code=502, detail=msg)


@router.get("/places")
def provider_places(
    q: str = Query(..., min_length=1, description="Search query for places"),
    place_type: Optional[str] = Query(None, description="Optional Google Places type filter"),
    lat: Optional[float] = Query(None, description="Optional location bias latitude"),
    lng: Optional[float] = Query(None, description="Optional location bias longitude"),
    max_results: int = Query(5, ge=1, le=20),
    auth: AuthContext = Depends(get_current_user),
):
    """Search places via Google Places API (New)."""
    location = {"latitude": lat, "longitude": lng} if (lat is not None and lng is not None) else None
    result = search_places(query=q.strip(), place_type=place_type, location=location, max_results=max_results)
    _raise_if_provider_error(result)
    return {"results": result}


@router.get("/hotels")
def provider_hotels(
    place: str = Query(..., min_length=1, description="Destination or area name"),
    budget: Optional[float] = Query(None, ge=0, description="Optional budget filter hint"),
    max_results: int = Query(5, ge=1, le=20),
    auth: AuthContext = Depends(get_current_user),
):
    """Search hotels via Google Places API (New)."""
    _ = budget  # Reserved for caller budget hints
    result = search_places(query=f"hotels in {place.strip()}", place_type="hotel", max_results=max_results)
    _raise_if_provider_error(result)
    return {"results": result}


@router.get("/restaurants")
def provider_restaurants(
    place: str = Query(..., min_length=1, description="Destination or area name"),
    cuisine: Optional[str] = Query(None, description="Optional cuisine filter"),
    max_results: int = Query(5, ge=1, le=20),
    auth: AuthContext = Depends(get_current_user),
):
    """Search restaurants via Google Places API (New)."""
    clean_place = place.strip()
    query = f"{cuisine.strip()} restaurants in {clean_place}" if (cuisine and cuisine.strip()) else f"restaurants in {clean_place}"
    result = search_places(query=query, place_type="restaurant", max_results=max_results)
    _raise_if_provider_error(result)
    return {"results": result}


@router.get("/weather")
def provider_weather(
    destination: str = Query(..., min_length=1, description="Destination city or region"),
    days: int = Query(5, ge=1, le=16),
    auth: AuthContext = Depends(get_current_user),
):
    """Retrieve live weather and multi-day forecast."""
    result = get_weather_data(destination.strip(), days=days)
    _raise_if_provider_error(result)
    return result


@router.post("/directions")
def provider_directions(
    payload: DirectionsRequest,
    auth: AuthContext = Depends(get_current_user),
):
    """Compute route distance, duration, and decoded GeoJSON LineString geometry."""
    origin = _normalize_waypoint(payload.origin)  # type: ignore[arg-type]
    destination = _normalize_waypoint(payload.destination)  # type: ignore[arg-type]
    travel_mode = normalize_travel_mode(payload.mode)

    result = compute_route(origin=origin, destination=destination, mode=travel_mode)
    _raise_if_provider_error(result)
    return result
