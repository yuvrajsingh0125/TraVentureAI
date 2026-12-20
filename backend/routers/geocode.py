import concurrent.futures
import logging
import math
import re
import threading
import time
from typing import Dict, List, Optional
import requests
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from backend.auth import AuthContext, can_write_trip, get_current_user
from backend.mongo_writes import canonical_update_one
from backend.schemas import GeocodeBatchRequest, GeocodeBatchResponse, GeocodeResult
from databases import geocode_cache_collection, itineraries_collection
from providers.maps import GOOGLE_MAPS_API_KEY, search_places
from providers.weather import geocode_location as weather_geocode

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/geocode", tags=["geocode"])

# Fast in-memory cache for coordinates: { normalized_query: dict }
_GEOCODE_CACHE: Dict[str, dict] = {}
# Negative-lookup TTL cache so repeated generic names don't burn external timeouts every toggle
_NEGATIVE_CACHE: Dict[str, float] = {}
_NEGATIVE_TTL_SECONDS = 120.0
_CACHE_LOCK = threading.Lock()

# Thread-local HTTP session for safe concurrent batch geocoding
_THREAD_LOCAL = threading.local()

# Guardrail against out-of-region / wrong-continent matches while supporting statewide road trips
MAX_PLACE_DISTANCE_KM = 350.0


def _get_http_session() -> requests.Session:
    session = getattr(_THREAD_LOCAL, "http_session", None)
    if session is None:
        session = requests.Session()
        session.headers.update({"User-Agent": "TraVentureAI/1.0 (Travel Assistant Map Canvas)"})
        _THREAD_LOCAL.http_session = session
    return session


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _is_within_destination(candidate: Optional[dict], dest_coords: Optional[dict]) -> bool:
    """Verify candidate coordinates stay plausibly near the trip destination."""
    if not candidate:
        return False
    if not dest_coords:
        return True
    dist = _haversine_km(candidate["lat"], candidate["lng"], dest_coords["lat"], dest_coords["lng"])
    return dist <= MAX_PLACE_DISTANCE_KM


def _cache_get(cache_key: str) -> Optional[dict]:
    """Read coordinates from RAM first, then persistent MongoDB geocode_cache."""
    with _CACHE_LOCK:
        if cache_key in _GEOCODE_CACHE:
            return _GEOCODE_CACHE[cache_key]
        neg_ts = _NEGATIVE_CACHE.get(cache_key)
        if neg_ts is not None:
            if (time.time() - neg_ts) < _NEGATIVE_TTL_SECONDS:
                return {"__miss__": True}
            del _NEGATIVE_CACHE[cache_key]

    try:
        doc = geocode_cache_collection.find_one({"key": cache_key}, {"_id": 0, "value": 1})
        if doc and isinstance(doc.get("value"), dict):
            with _CACHE_LOCK:
                _GEOCODE_CACHE[cache_key] = doc["value"]
            return doc["value"]
    except Exception:
        pass
    return None


def _cache_set(cache_key: str, value: dict) -> None:
    """Store resolved coordinates in both RAM and MongoDB geocode_cache."""
    with _CACHE_LOCK:
        _NEGATIVE_CACHE.pop(cache_key, None)
        _GEOCODE_CACHE[cache_key] = value
    try:
        geocode_cache_collection.update_one(
            {"key": cache_key},
            {"$set": {"key": cache_key, "value": value}},
            upsert=True,
        )
    except Exception:
        pass


def _cache_miss(cache_key: str) -> None:
    with _CACHE_LOCK:
        _NEGATIVE_CACHE[cache_key] = time.time()


def _place_tokens_match(clean_place: str, clean_dest: Optional[str], candidate_name: str) -> bool:
    """Reject fuzzy city-center fallbacks from Places Text Search when query tokens don't match candidate."""
    dest_tokens = set(re.findall(r"[a-z0-9]{3,}", (clean_dest or "").lower()))
    place_tokens = [t for t in re.findall(r"[a-z0-9]{3,}", clean_place.lower()) if t not in dest_tokens]
    if not place_tokens:
        return True
    haystack = candidate_name.lower()
    return any(tok in haystack for tok in place_tokens)


def _resolve_with_google_places(
    clean_place: str,
    clean_dest: Optional[str],
    queries: List[str],
    dest_coords: Optional[dict] = None,
) -> Optional[dict]:
    """Resolve real landmark/dining coordinates quickly using Google Places Text Search."""
    if not GOOGLE_MAPS_API_KEY:
        return None

    loc_bias = None
    if dest_coords:
        loc_bias = {
            "latitude": dest_coords["lat"],
            "longitude": dest_coords["lng"],
            "radius": 50000.0,
        }

    for query in queries:
        matches = search_places(query=query, location=loc_bias, max_results=1)
        if isinstance(matches, list) and len(matches) > 0:
            first = matches[0]
            loc = first.get("location") or {}
            lat, lng = loc.get("latitude"), loc.get("longitude")
            matched_name = first.get("name") or query
            if lat is not None and lng is not None:
                if not _place_tokens_match(clean_place, clean_dest, matched_name):
                    continue
                candidate = {
                    "lat": float(lat),
                    "lng": float(lng),
                    "name": matched_name,
                    "source": "google_places",
                }
                if _is_within_destination(candidate, dest_coords):
                    return candidate
    return None


def _resolve_with_nominatim(
    query: str,
    viewbox: Optional[str] = None,
    bounded: bool = False
) -> Optional[dict]:
    """Query OpenStreetMap Nominatim API with optional viewbox bounding."""
    url = "https://nominatim.openstreetmap.org/search"
    params: Dict[str, object] = {"q": query, "format": "json", "limit": 1}
    if viewbox:
        params["viewbox"] = viewbox
        if bounded:
            params["bounded"] = 1
    try:
        resp = _get_http_session().get(url, params=params, timeout=3)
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


def _build_place_queries(clean_place: str, clean_dest: Optional[str]) -> List[str]:
    """Generate clean, non-redundant search queries including parenthetical stripping."""
    variants = [clean_place]
    # e.g., "LMB (Lakshmi Mishthan Bhandar)" -> ["Lakshmi Mishthan Bhandar", "LMB"]
    paren_match = re.match(r"^(.*?)\((.*?)\)(.*)$", clean_place)
    if paren_match:
        inner = paren_match.group(2).strip()
        outer = f"{paren_match.group(1).strip()} {paren_match.group(3).strip()}".strip()
        if inner:
            variants.append(inner)
        if outer and outer not in variants:
            variants.append(outer)

    queries: List[str] = []
    for variant in variants:
        if clean_dest and clean_dest.lower() not in variant.lower():
            q = f"{variant}, {clean_dest}"
        else:
            q = variant
        if q not in queries:
            queries.append(q)
    return queries


def resolve_destination_coordinates(destination: str) -> Optional[dict]:
    """Resolve coordinates for destination city/area using cache, Google Places, Open-Meteo, or Nominatim."""
    clean_dest = destination.strip()
    cache_key = f"__dest__{clean_dest}".lower()
    cached = _cache_get(cache_key)
    if cached and not cached.get("__miss__"):
        return cached

    # Open-Meteo geocoder is fast, free, and avoids Nominatim rate-limit stalls
    meteo_res = weather_geocode(clean_dest)
    if meteo_res and "latitude" in meteo_res and "longitude" in meteo_res:
        coords = {
            "lat": float(meteo_res["latitude"]),
            "lng": float(meteo_res["longitude"]),
            "name": f"{meteo_res.get('name', clean_dest)}, {meteo_res.get('country', '')}".strip(", "),
            "source": "open-meteo"
        }
        _cache_set(cache_key, coords)
        return coords

    gp_res = _resolve_with_google_places(clean_dest, None, [clean_dest], dest_coords=None)
    if gp_res:
        _cache_set(cache_key, gp_res)
        return gp_res

    res = _resolve_with_nominatim(clean_dest)
    if res:
        _cache_set(cache_key, res)
        return res

    return None


def resolve_place_coordinates(
    place: str,
    destination: Optional[str] = None,
    dest_coords: Optional[dict] = None
) -> Optional[dict]:
    """
    Resolve coordinates for a given place, prioritizing RAM/Mongo cache and Google Places
    while keeping all results strictly within the destination region.
    """
    clean_place = place.strip()
    clean_dest = destination.strip() if destination else None

    if clean_dest and dest_coords is None:
        dest_coords = resolve_destination_coordinates(clean_dest)

    cache_key = f"{clean_place}::{clean_dest or ''}".lower()
    cached = _cache_get(cache_key)
    if cached:
        if cached.get("__miss__"):
            return None
        if _is_within_destination(cached, dest_coords):
            return cached
        with _CACHE_LOCK:
            _GEOCODE_CACHE.pop(cache_key, None)

    queries = _build_place_queries(clean_place, clean_dest)

    # Tier 1: Google Places Text Search (accurate landmark/restaurant coordinates, ~0.25s)
    gp_res = _resolve_with_google_places(clean_place, clean_dest, queries, dest_coords=dest_coords)
    if gp_res:
        _cache_set(cache_key, gp_res)
        return gp_res

    # Tier 2: Single fast bounded Nominatim lookup as fallback
    viewbox = None
    if dest_coords:
        lat, lng = dest_coords["lat"], dest_coords["lng"]
        viewbox = f"{lng - 2.0},{lat + 2.0},{lng + 2.0},{lat - 2.0}"

    if queries:
        res = _resolve_with_nominatim(queries[0], viewbox=viewbox, bounded=bool(viewbox))
        if _is_within_destination(res, dest_coords):
            _cache_set(cache_key, res)
            return res

    _cache_miss(cache_key)
    return None


def _persist_trip_coordinates(
    trip_id: str,
    resolved_map: Dict[str, dict],
    dest_coords: Optional[dict],
    auth: Optional[AuthContext] = None,
) -> None:
    """Persist resolved item & destination coordinates onto the canonical MongoDB trip document."""
    if not trip_id or not ObjectId.is_valid(trip_id):
        return
    try:
        oid = ObjectId(trip_id)
        doc = itineraries_collection.find_one({"_id": oid})
        if not doc:
            return
        if auth is not None and not can_write_trip(doc, auth):
            raise HTTPException(status_code=403, detail="Permission denied")

        update_fields: Dict[str, object] = {}

        daily_plan = doc.get("dailyPlan")
        if isinstance(daily_plan, list):
            daily_changed = False
            for day in daily_plan:
                if not isinstance(day, dict):
                    continue
                for act in day.get("activities") or []:
                    if not isinstance(act, dict):
                        continue
                    place_name = act.get("activity") or act.get("location") or act.get("place")
                    coords = resolved_map.get(place_name) if place_name else None
                    if not coords and act.get("location"):
                        coords = resolved_map.get(act["location"])
                    if coords and (act.get("lat") != coords["lat"] or act.get("lng") != coords["lng"]):
                        act["lat"] = coords["lat"]
                        act["lng"] = coords["lng"]
                        act["geocodeSource"] = coords.get("source")
                        daily_changed = True
            if daily_changed:
                update_fields["dailyPlan"] = daily_plan

        stops = doc.get("stops")
        if isinstance(stops, list):
            stops_changed = False
            for stop in stops:
                if not isinstance(stop, dict):
                    continue
                stop_name = stop.get("name") or stop.get("place")
                coords = resolved_map.get(stop_name) if stop_name else None
                if coords and (stop.get("lat") != coords["lat"] or stop.get("lng") != coords["lng"]):
                    stop["lat"] = coords["lat"]
                    stop["lng"] = coords["lng"]
                    stop["geocodeSource"] = coords.get("source")
                    stops_changed = True
            if stops_changed:
                update_fields["stops"] = stops

        # Legacy fallback for unmigrated tripPlan-only documents
        if daily_plan is None and isinstance(doc.get("tripPlan"), list):
            trip_plan = doc["tripPlan"]
            legacy_changed = False
            for day in trip_plan:
                if not isinstance(day, dict):
                    continue
                for item in (day.get("activities") or []) + (day.get("stops") or []):
                    if not isinstance(item, dict):
                        continue
                    place_name = item.get("place") or item.get("activity") or item.get("name")
                    coords = resolved_map.get(place_name) if place_name else None
                    if coords and (item.get("lat") != coords["lat"] or item.get("lng") != coords["lng"]):
                        item["lat"] = coords["lat"]
                        item["lng"] = coords["lng"]
                        item["geocodeSource"] = coords.get("source")
                        legacy_changed = True
            if legacy_changed:
                update_fields["tripPlan"] = trip_plan

        if dest_coords and doc.get("destinationCoords") != dest_coords:
            update_fields["destinationCoords"] = dest_coords

        if update_fields:
            canonical_update_one(itineraries_collection, {"_id": oid}, set_fields=update_fields)
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning(f"Failed persisting trip coordinates for {trip_id}: {exc}")


@router.get("", response_model=GeocodeResult)
def geocode_single(
    place: str = Query(..., description="Place name to geocode"),
    destination: Optional[str] = Query(None, description="Optional destination city context"),
    auth: AuthContext = Depends(get_current_user),
):
    """Geocode a single place name with optional destination context."""
    dest_coords = resolve_destination_coordinates(destination) if destination else None
    res = resolve_place_coordinates(place, destination, dest_coords=dest_coords)
    if res:
        return res

    if dest_coords and destination:
        return {
            "lat": dest_coords["lat"],
            "lng": dest_coords["lng"],
            "name": f"{place} ({destination} area)",
            "source": "destination_approx"
        }

    raise HTTPException(status_code=404, detail=f"Coordinates not found for '{place}'")


@router.post("/batch", response_model=GeocodeBatchResponse)
def geocode_batch(payload: GeocodeBatchRequest, auth: AuthContext = Depends(get_current_user)):
    """
    Batch geocode multiple places within a destination concurrently.
    Persists newly resolved coordinates back to MongoDB when trip_id is supplied.
    """
    if payload.trip_id and ObjectId.is_valid(payload.trip_id):
        trip_doc = itineraries_collection.find_one({"_id": ObjectId(payload.trip_id)})
        if trip_doc and not can_write_trip(trip_doc, auth):
            raise HTTPException(status_code=403, detail="Permission denied")

    dest_coords: Optional[dict] = None
    if payload.destination:
        dest_coords = resolve_destination_coordinates(payload.destination)

    unique_places = list(dict.fromkeys(payload.places))
    resolved_raw: Dict[str, Optional[dict]] = {}

    if unique_places:
        workers = min(5, len(unique_places))
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            future_map = {
                pool.submit(resolve_place_coordinates, place, payload.destination, dest_coords): place
                for place in unique_places
            }
            for fut in concurrent.futures.as_completed(future_map):
                place = future_map[fut]
                try:
                    resolved_raw[place] = fut.result()
                except Exception:
                    resolved_raw[place] = None

    results: Dict[str, Optional[GeocodeResult]] = {}
    persist_map: Dict[str, dict] = {}

    for idx, place in enumerate(payload.places):
        coords = resolved_raw.get(place)

        # Fallback with deterministic radial jitter if exact geocode fails or was rejected as out-of-region
        if not coords and dest_coords:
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

        results[place] = GeocodeResult(**coords) if coords else None
        if coords:
            persist_map[place] = coords

    if payload.trip_id and persist_map:
        _persist_trip_coordinates(payload.trip_id, persist_map, dest_coords, auth=auth)

    dest_result = GeocodeResult(**dest_coords) if dest_coords else None
    return GeocodeBatchResponse(results=results, destination_coords=dest_result)
