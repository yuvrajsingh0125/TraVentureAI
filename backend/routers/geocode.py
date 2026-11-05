import math
import logging
from typing import Optional, Dict
import requests
from fastapi import APIRouter, HTTPException, Query
from backend.schemas import GeocodeResult, GeocodeBatchRequest, GeocodeBatchResponse
from providers.weather import geocode_location as weather_geocode

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/geocode", tags=["geocode"])

# Fast in-memory cache for coordinates: { normalized_query: dict }
_GEOCODE_CACHE: Dict[str, dict] = {}


def _resolve_with_nominatim(query: str) -> Optional[dict]:
    """Query OpenStreetMap Nominatim API with a polite User-Agent."""
    url = "https://nominatim.openstreetmap.org/search"
    headers = {"User-Agent": "TraVentureAI/1.0 (Travel Assistant Map Canvas)"}
    params = {"q": query, "format": "json", "limit": 1}
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list) and len(data) > 0:
                first = data[0]
                return {
                    "lat": float(first["lat"]),
                    "lng": float(first["lon"]),
                    "name": first.get("display_name"),
                    "source": "nominatim"
                }
    except Exception as exc:
        logger.warning(f"Nominatim lookup failed for '{query}': {exc}")
    return None


def resolve_place_coordinates(place: str, destination: Optional[str] = None) -> Optional[dict]:
    """
    Resolve coordinates for a given place, prioritizing exact Nominatim match,
    then combining with destination context.
    """
    clean_place = place.strip()
    clean_dest = destination.strip() if destination else None

    cache_key = f"{clean_place}::{clean_dest or ''}".lower()
    if cache_key in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[cache_key]

    # 1. Try combined query "place, destination" if destination is provided
    if clean_dest and clean_dest.lower() not in clean_place.lower():
        res = _resolve_with_nominatim(f"{clean_place}, {clean_dest}")
        if res:
            _GEOCODE_CACHE[cache_key] = res
            return res

    # 2. Try place alone
    res = _resolve_with_nominatim(clean_place)
    if res:
        _GEOCODE_CACHE[cache_key] = res
        return res

    return None


def resolve_destination_coordinates(destination: str) -> Optional[dict]:
    """Resolve coordinates for destination city/area using Nominatim or Open-Meteo."""
    clean_dest = destination.strip()
    cache_key = f"__dest__{clean_dest}".lower()
    if cache_key in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[cache_key]

    # Try Nominatim first
    res = _resolve_with_nominatim(clean_dest)
    if res:
        _GEOCODE_CACHE[cache_key] = res
        return res

    # Fallback to Open-Meteo geocoding
    meteo_res = weather_geocode(clean_dest)
    if meteo_res and "latitude" in meteo_res and "longitude" in meteo_res:
        coords = {
            "lat": float(meteo_res["latitude"]),
            "lng": float(meteo_res["longitude"]),
            "name": f"{meteo_res.get('name', clean_dest)}, {meteo_res.get('country', '')}".strip(", "),
            "source": "open-meteo"
        }
        _GEOCODE_CACHE[cache_key] = coords
        return coords

    return None


@router.get("", response_model=GeocodeResult)
def geocode_single(
    place: str = Query(..., description="Place name to geocode"),
    destination: Optional[str] = Query(None, description="Optional destination city context")
):
    """Geocode a single place name with optional destination context."""
    res = resolve_place_coordinates(place, destination)
    if res:
        return res

    # If place wasn't found but destination was given, fallback to destination coords
    if destination:
        dest_coords = resolve_destination_coordinates(destination)
        if dest_coords:
            return {
                "lat": dest_coords["lat"],
                "lng": dest_coords["lng"],
                "name": f"{place} ({destination} area)",
                "source": "destination_approx"
            }

    raise HTTPException(status_code=404, detail=f"Coordinates not found for '{place}'")


@router.post("/batch", response_model=GeocodeBatchResponse)
def geocode_batch(payload: GeocodeBatchRequest):
    """
    Batch geocode multiple places within a destination.
    Guarantees every place gets sensible coordinates through a deterministic fallback.
    """
    dest_coords: Optional[dict] = None
    if payload.destination:
        dest_coords = resolve_destination_coordinates(payload.destination)

    results: Dict[str, Optional[GeocodeResult]] = {}

    for idx, place in enumerate(payload.places):
        coords = resolve_place_coordinates(place, payload.destination)

        # Fallback with deterministic radial jitter if exact geocode fails but destination is known
        if not coords and dest_coords:
            # Radial dispersion: radius ~ 600m to 1.5km
            angle = (idx * 1.37) % (2 * math.pi)
            jitter_radius = 0.006 + (idx % 4) * 0.003
            jitter_lat = dest_coords["lat"] + (math.sin(angle) * jitter_radius)
            jitter_lng = dest_coords["lng"] + (math.cos(angle) * jitter_radius)
            coords = {
                "lat": round(jitter_lat, 6),
                "lng": round(jitter_lng, 6),
                "name": f"{place} ({payload.destination})",
                "source": "destination_approx"
            }

        if coords:
            results[place] = GeocodeResult(**coords)
        else:
            results[place] = None

    dest_result = GeocodeResult(**dest_coords) if dest_coords else None
    return GeocodeBatchResponse(results=results, destination_coords=dest_result)
