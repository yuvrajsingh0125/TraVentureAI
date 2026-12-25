from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from backend.auth import AuthContext, get_current_user
from providers.weather import get_weather_data

router = APIRouter(prefix="/api/providers", tags=["providers"])


class WeatherLocation(BaseModel):
    name: Optional[str] = None
    latitude: float
    longitude: float
    country: Optional[str] = None
    admin1: Optional[str] = None
    timezone: Optional[str] = None


class WeatherCurrent(BaseModel):
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    weather_code: Optional[int] = None
    condition: str


class WeatherDailyItem(BaseModel):
    date: str
    condition: str
    temp_max_c: Optional[float] = None
    temp_min_c: Optional[float] = None
    precipitation_prob_pct: Optional[float] = None


class WeatherResponse(BaseModel):
    location: WeatherLocation
    current: WeatherCurrent
    daily: List[WeatherDailyItem]
    provider: str


@router.get("/weather", response_model=WeatherResponse)
def get_weather(
    destination: str = Query(..., min_length=1, max_length=200, description="Destination city or region name"),
    days: int = Query(5, ge=1, le=16, description="Forecast days (1-16, default 5)"),
    auth: AuthContext = Depends(get_current_user),
):
    """Fetch live weather and multi-day forecast for a destination."""
    _ = auth
    clean_dest = destination.strip()
    if not clean_dest:
        raise HTTPException(status_code=400, detail="Destination name must be a non-empty string")

    try:
        data = get_weather_data(clean_dest, days=days)
    except Exception:
        raise HTTPException(status_code=502, detail="Weather provider unavailable")

    if not isinstance(data, dict):
        raise HTTPException(status_code=502, detail="Invalid response from weather provider")

    if "error" in data:
        err = str(data["error"])
        lower = err.lower()
        if "non-empty string" in lower:
            raise HTTPException(status_code=400, detail=err)
        if "could not find coordinates" in lower:
            raise HTTPException(status_code=404, detail=err)
        raise HTTPException(status_code=502, detail=err)

    try:
        return WeatherResponse.model_validate(data)
    except Exception:
        raise HTTPException(status_code=502, detail="Malformed payload from weather provider")
