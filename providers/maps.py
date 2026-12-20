import os
import requests
from config import maps_demo_key

GOOGLE_MAPS_API_KEY = maps_demo_key or os.getenv('MAPS_DEMO') or os.getenv('GOOGLE_MAPS_API_KEY')

PLACES_API_URL = "https://places.googleapis.com/v1/places:searchText"
NEARBY_API_URL = "https://places.googleapis.com/v1/places:searchNearby"
PLACE_DETAILS_URL = "https://places.googleapis.com/v1/places"
ROUTES_API_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"

PLACE_FIELD_MASK = (
    "places.id,"
    "places.displayName,"
    "places.formattedAddress,"
    "places.location,"
    "places.rating,"
    "places.userRatingCount,"
    "places.priceLevel,"
    "places.googleMapsUri,"
    "places.websiteUri"
)

PLACE_DETAILS_FIELD_MASK = (
    "id,displayName,formattedAddress,location,rating,userRatingCount,priceLevel,"
    "nationalPhoneNumber,internationalPhoneNumber,regularOpeningHours.openNow,"
    "regularOpeningHours.weekdayDescriptions,editorialSummary,reviews,"
    "websiteUri,googleMapsUri"
)

PRICE_MAP = {
    "PRICE_LEVEL_FREE": "Free",
    "PRICE_LEVEL_INEXPENSIVE": "$",
    "PRICE_LEVEL_MODERATE": "$$",
    "PRICE_LEVEL_EXPENSIVE": "$$$",
    "PRICE_LEVEL_VERY_EXPENSIVE": "$$$$"
}

_MODE_ALIASES = {
    "walk": "WALK",
    "walking": "WALK",
    "bicycle": "BICYCLE",
    "cycling": "BICYCLE",
    "bike": "BICYCLE",
    "public_transport": "TRANSIT",
    "train": "TRANSIT",
    "transit": "TRANSIT",
    "car": "DRIVE",
    "driving": "DRIVE",
    "mixed": "DRIVE",
    "drive": "DRIVE",
}


def decode_polyline(encoded: str) -> list[list[float]]:
    """Decode a Google encoded polyline string (1e-5 precision) into GeoJSON [lng, lat] pairs."""
    if not encoded or not isinstance(encoded, str):
        return []

    coords: list[list[float]] = []
    index = 0
    lat = 0
    lng = 0
    length = len(encoded)

    while index < length:
        for is_lng in (False, True):
            shift = 0
            result = 0
            while index < length:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if is_lng:
                lng += delta
            else:
                lat += delta
        coords.append([round(lng * 1e-5, 6), round(lat * 1e-5, 6)])

    return coords


def normalize_travel_mode(mode: str | None) -> str:
    """Normalize TraVentureAI/mean_mini travel modes into Google Routes API travelMode."""
    if not isinstance(mode, str) or not mode.strip():
        return "DRIVE"
    return _MODE_ALIASES.get(mode.strip().lower(), "DRIVE")


def _normalize_place(raw_place):
    """Normalize raw Google Places API response into a clean dictionary."""
    if not isinstance(raw_place, dict):
        return {}

    display_name = raw_place.get("displayName", {})
    name = display_name.get("text") if isinstance(display_name, dict) else str(display_name)

    raw_price = raw_place.get("priceLevel")
    price_level = PRICE_MAP.get(raw_price, raw_price)

    return {
        "id": raw_place.get("id"),
        "name": name,
        "address": raw_place.get("formattedAddress"),
        "rating": raw_place.get("rating"),
        "user_ratings_total": raw_place.get("userRatingCount"),
        "price_level": price_level,
        "location": raw_place.get("location"),
        "google_maps_url": raw_place.get("googleMapsUri"),
        "website": raw_place.get("websiteUri")
    }


def search_places(query, place_type=None, location=None, max_results=5):
    """
    Search places using Google Places API (New) Text Search.
    
    :param query: Free-text search string (e.g. 'hotels in Manali')
    :param place_type: Optional place type filter (e.g. 'hotel', 'restaurant', 'tourist_attraction')
    :param location: Optional dict with 'latitude' and 'longitude' for location bias
    :param max_results: Maximum number of places to return (default: 5)
    :return: List of normalized place dictionaries
    """
    if not GOOGLE_MAPS_API_KEY:
        return {"error": "Google Maps API key is not configured."}

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
        "X-Goog-FieldMask": PLACE_FIELD_MASK
    }

    payload = {
        "textQuery": query,
        "languageCode": "en",
        "pageSize": min(max(int(max_results), 1), 20)
    }

    if place_type:
        payload["includedType"] = place_type.lower()

    if isinstance(location, dict) and "latitude" in location and "longitude" in location:
        radius = float(location.get("radius", 5000.0))
        payload["locationBias"] = {
            "circle": {
                "center": {
                    "latitude": float(location["latitude"]),
                    "longitude": float(location["longitude"])
                },
                "radius": radius
            }
        }

    try:
        response = requests.post(PLACES_API_URL, headers=headers, json=payload, timeout=10)
        if response.status_code != 200:
            return {"error": f"Places API error (HTTP {response.status_code}): {response.text}"}

        data = response.json()
        raw_places = data.get("places", [])
        return [_normalize_place(p) for p in raw_places]

    except requests.RequestException as e:
        return {"error": f"Request failed: {str(e)}"}


def search_nearby(latitude, longitude, place_type=None, radius=1500, max_results=5):
    """
    Search nearby places using Google Places API (New) Nearby Search.
    
    :param latitude: Latitude float
    :param longitude: Longitude float
    :param place_type: Optional type filter (e.g. 'restaurant', 'cafe', 'tourist_attraction')
    :param radius: Search radius in meters (default: 1500)
    :param max_results: Maximum number of places (default: 5, max: 20)
    :return: List of normalized place dictionaries
    """
    if not GOOGLE_MAPS_API_KEY:
        return {"error": "Google Maps API key is not configured."}

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
        "X-Goog-FieldMask": PLACE_FIELD_MASK
    }

    payload = {
        "locationRestriction": {
            "circle": {
                "center": {
                    "latitude": float(latitude),
                    "longitude": float(longitude)
                },
                "radius": float(radius)
            }
        },
        "maxResultCount": min(max(int(max_results), 1), 20)
    }

    if place_type:
        payload["includedTypes"] = [place_type.lower()] if isinstance(place_type, str) else place_type

    try:
        response = requests.post(NEARBY_API_URL, headers=headers, json=payload, timeout=10)
        if response.status_code != 200:
            return {"error": f"Nearby Search API error (HTTP {response.status_code}): {response.text}"}

        data = response.json()
        raw_places = data.get("places", [])
        return [_normalize_place(p) for p in raw_places]

    except requests.RequestException as e:
        return {"error": f"Request failed: {str(e)}"}


def compute_route(origin, destination, mode="DRIVE"):
    """
    Compute driving/walking route and estimated travel time using Google Routes API (New).
    
    :param origin: Origin address string or {"latitude": ..., "longitude": ...}
    :param destination: Destination address string or {"latitude": ..., "longitude": ...}
    :param mode: Travel mode: 'DRIVE', 'WALK', 'BICYCLE', 'TRANSIT' (default: 'DRIVE')
    :return: Dict with distance_km, duration_minutes, description, and warnings
    """
    if not GOOGLE_MAPS_API_KEY:
        return {"error": "Google Maps API key is not configured."}

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
        "X-Goog-FieldMask": (
            "routes.duration,routes.distanceMeters,routes.description,"
            "routes.warnings,routes.polyline.encodedPolyline"
        ),
    }

    def _format_waypoint(point):
        if isinstance(point, dict) and "latitude" in point and "longitude" in point:
            return {
                "location": {
                    "latLng": {
                        "latitude": float(point["latitude"]),
                        "longitude": float(point["longitude"])
                    }
                }
            }
        return {"address": str(point)}

    travel_mode = normalize_travel_mode(mode)

    payload = {
        "origin": _format_waypoint(origin),
        "destination": _format_waypoint(destination),
        "travelMode": travel_mode
    }

    try:
        response = requests.post(ROUTES_API_URL, headers=headers, json=payload, timeout=10)
        if response.status_code != 200:
            return {"error": f"Routes API error (HTTP {response.status_code}): {response.text}"}

        data = response.json()
        routes = data.get("routes", [])
        if not routes:
            return {"error": "No route found between the specified locations."}

        primary_route = routes[0]
        distance_meters = primary_route.get("distanceMeters", 0)
        duration_raw = primary_route.get("duration", "0s")

        # Parse duration string like "1912s"
        duration_seconds = 0
        if isinstance(duration_raw, str) and duration_raw.endswith("s"):
            try:
                duration_seconds = int(duration_raw[:-1])
            except ValueError:
                duration_seconds = 0

        encoded_poly = (primary_route.get("polyline") or {}).get("encodedPolyline") or ""
        decoded_coords = decode_polyline(encoded_poly)
        geometry = {"type": "LineString", "coordinates": decoded_coords} if decoded_coords else None
        distance_km = round(distance_meters / 1000.0, 1)
        duration_min = round(duration_seconds / 60.0)

        return {
            "origin": str(origin),
            "destination": str(destination),
            "mode": travel_mode,
            "distance_km": distance_km,
            "duration_minutes": duration_min,
            "distanceKm": distance_km,
            "durationMin": duration_min,
            "geometry": geometry,
            "description": primary_route.get("description", ""),
            "warnings": primary_route.get("warnings", [])
        }

    except requests.RequestException as e:
        return {"error": f"Request failed: {str(e)}"}


def fetch_place_details(place_id=None, query=None):
    """
    Fetch detailed place information (opening hours, phone, summary, top reviews)
    using Google Places API (New) Place Details.

    :param place_id: Google Place ID string (optional if query is provided)
    :param query: Free-text place query used to resolve place_id if omitted
    :return: Normalized place details dict or {"error": ...}
    """
    if not GOOGLE_MAPS_API_KEY:
        return {"error": "Google Maps API key is not configured."}

    resolved_id = place_id.strip() if isinstance(place_id, str) and place_id.strip() else None
    if not resolved_id:
        if not isinstance(query, str) or not query.strip():
            return {"error": "Either 'place_id' or 'query' must be provided."}
        matches = search_places(query=query.strip(), max_results=1)
        if isinstance(matches, dict) and "error" in matches:
            return matches
        if not matches:
            return {"error": f"No place found matching '{query}'."}
        resolved_id = matches[0].get("id")
        if not resolved_id:
            return {"error": f"Matched place for '{query}' has no place ID."}

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
        "X-Goog-FieldMask": PLACE_DETAILS_FIELD_MASK,
    }

    try:
        response = requests.get(f"{PLACE_DETAILS_URL}/{resolved_id}", headers=headers, timeout=10)
        if response.status_code != 200:
            return {"error": f"Place Details API error (HTTP {response.status_code}): {response.text}"}

        raw = response.json()
        base = _normalize_place(raw)
        hours_obj = raw.get("regularOpeningHours") or {}
        summary_obj = raw.get("editorialSummary") or {}

        reviews_clean = []
        for rev in (raw.get("reviews") or [])[:3]:
            author = (rev.get("authorAttribution") or {}).get("displayName", "Visitor")
            text_val = (rev.get("text") or {}).get("text", "")
            if len(text_val) > 220:
                text_val = text_val[:217].rstrip() + "..."
            reviews_clean.append({
                "author": author,
                "rating": rev.get("rating"),
                "text": text_val,
            })

        base.update({
            "phone": raw.get("internationalPhoneNumber") or raw.get("nationalPhoneNumber"),
            "open_now": hours_obj.get("openNow"),
            "opening_hours": hours_obj.get("weekdayDescriptions") or [],
            "summary": summary_obj.get("text"),
            "reviews": reviews_clean,
        })
        return base

    except requests.RequestException as e:
        return {"error": f"Request failed: {str(e)}"}


