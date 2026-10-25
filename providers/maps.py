import os
import requests
from config import maps_demo_key

GOOGLE_MAPS_API_KEY = maps_demo_key or os.getenv('MAPS_DEMO') or os.getenv('GOOGLE_MAPS_API_KEY')

PLACES_API_URL = "https://places.googleapis.com/v1/places:searchText"
NEARBY_API_URL = "https://places.googleapis.com/v1/places:searchNearby"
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

PRICE_MAP = {
    "PRICE_LEVEL_FREE": "Free",
    "PRICE_LEVEL_INEXPENSIVE": "$",
    "PRICE_LEVEL_MODERATE": "$$",
    "PRICE_LEVEL_EXPENSIVE": "$$$",
    "PRICE_LEVEL_VERY_EXPENSIVE": "$$$$"
}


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
        "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.description,routes.warnings"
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

    valid_modes = {"DRIVE", "WALK", "BICYCLE", "TRANSIT"}
    travel_mode = mode.upper() if isinstance(mode, str) and mode.upper() in valid_modes else "DRIVE"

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

        return {
            "origin": str(origin),
            "destination": str(destination),
            "mode": travel_mode,
            "distance_km": round(distance_meters / 1000.0, 1),
            "duration_minutes": round(duration_seconds / 60.0),
            "description": primary_route.get("description", ""),
            "warnings": primary_route.get("warnings", [])
        }

    except requests.RequestException as e:
        return {"error": f"Request failed: {str(e)}"}

