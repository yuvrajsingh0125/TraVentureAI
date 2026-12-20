"""
Unit and integration tests for `get_place_details` and `get_current_location` tools
and chat geolocation plumbing in TraVentureAI.

Execution Runtime: Python 3.14 (in .linuxenv/bin/python)
Framework: Python standard library unittest
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

cur = os.path.abspath(os.path.dirname(__file__))
while cur and cur != os.path.dirname(cur):
    if os.path.exists(os.path.join(cur, "backend")):
        if cur not in sys.path:
            sys.path.insert(0, cur)
        break
    cur = os.path.dirname(cur)

from bson import ObjectId
from fastapi.testclient import TestClient
import config
from backend.main import app
from providers.maps import (
    compute_route,
    decode_polyline,
    fetch_place_details,
    normalize_travel_mode,
)
from ai_agent import (
    registry,
    SYSTEM_PROMPT,
    get_place_details,
    get_current_location,
    set_active_user_location,
    reset_active_user_location,
    _active_user_location,
)


class TestMapsToolsRegistry(unittest.TestCase):
    """Verify new tools are registered with valid OpenAI schemas and documented in SYSTEM_PROMPT."""

    def test_tools_registered_and_in_prompt(self):
        for tool_name in ("get_place_details", "get_current_location"):
            self.assertIn(tool_name, registry)
            self.assertTrue(callable(registry[tool_name]["function"]))
            fn = registry[tool_name]["schema"]["function"]
            self.assertEqual(fn["name"], tool_name)
            self.assertIn(tool_name, SYSTEM_PROMPT)


class TestPlaceDetailsTool(unittest.TestCase):
    """Verify fetch_place_details and get_place_details formatting and edge cases."""

    def test_missing_args_returns_error(self):
        res = fetch_place_details()
        self.assertIn("error", res)
        text = get_place_details({})
        self.assertIn("Error", text)

    @patch("providers.maps.GOOGLE_MAPS_API_KEY", "test-fake-key")
    @patch("providers.maps.requests.get")
    def test_fetch_by_place_id_success(self, mock_get):
        mock_res = MagicMock()
        mock_res.status_code = 200
        mock_res.json.return_value = {
            "id": "ChIJ_hawa_mahal",
            "displayName": {"text": "Hawa Mahal"},
            "formattedAddress": "Hawa Mahal Rd, Badi Choupad, Jaipur",
            "rating": 4.6,
            "userRatingCount": 145000,
            "priceLevel": "PRICE_LEVEL_INEXPENSIVE",
            "internationalPhoneNumber": "+91 141 261 8862",
            "regularOpeningHours": {
                "openNow": True,
                "weekdayDescriptions": ["Monday: 9:00 AM – 5:00 PM"],
            },
            "editorialSummary": {"text": "Iconic 1799 sandstone palace with 953 jharokha windows."},
            "reviews": [
                {"authorAttribution": {"displayName": "Asha"}, "rating": 5, "text": {"text": "Stunning architecture."}}
            ],
            "googleMapsUri": "https://maps.google.com/?cid=123",
        }
        mock_get.return_value = mock_res

        formatted = get_place_details({"place_id": "ChIJ_hawa_mahal"})
        self.assertIn("Place Details for Hawa Mahal:", formatted)
        self.assertIn("Open now", formatted)
        self.assertIn("+91 141 261 8862", formatted)
        self.assertIn("Monday: 9:00 AM – 5:00 PM", formatted)
        self.assertIn("Stunning architecture.", formatted)

    @patch("providers.maps.GOOGLE_MAPS_API_KEY", "test-fake-key")
    @patch("providers.maps.search_places")
    @patch("providers.maps.requests.get")
    def test_fetch_by_query_lookup(self, mock_get, mock_search):
        mock_search.return_value = [{"id": "ChIJ_resolved", "name": "City Palace"}]
        mock_res = MagicMock()
        mock_res.status_code = 200
        mock_res.json.return_value = {
            "id": "ChIJ_resolved",
            "displayName": {"text": "City Palace"},
            "formattedAddress": "Tulsi Marg, Jaipur",
        }
        mock_get.return_value = mock_res

        details = fetch_place_details(query="City Palace, Jaipur")
        self.assertEqual(details["id"], "ChIJ_resolved")
        self.assertEqual(details["name"], "City Palace")
        mock_search.assert_called_once()


class TestCurrentLocationTool(unittest.TestCase):
    """Verify get_current_location ContextVar lookup and FastAPI /api/chat propagation."""

    def test_location_not_shared_message(self):
        token = set_active_user_location(None)
        try:
            text = get_current_location()
            self.assertIn("not currently shared", text)
        finally:
            reset_active_user_location(token)

    @patch("ai_agent.requests.get")
    def test_location_shared_returns_coords_and_address(self, mock_get):
        mock_res = MagicMock()
        mock_res.status_code = 200
        mock_res.json.return_value = {"display_name": "MI Road, Jaipur, Rajasthan, India"}
        mock_get.return_value = mock_res

        token = set_active_user_location({"lat": 26.9154, "lng": 75.8189, "accuracy": 25.4})
        try:
            text = get_current_location()
            self.assertIn("Latitude: 26.9154", text)
            self.assertIn("Longitude: 75.8189", text)
            self.assertIn("Accuracy: ~25 meters", text)
            self.assertIn("MI Road, Jaipur", text)
        finally:
            reset_active_user_location(token)

    def test_chat_endpoint_sets_and_resets_location_context(self):
        client = TestClient(app)
        observed = {}

        def fake_agentic(messages_payload):
            observed["location"] = _active_user_location.get()
            observed["last_user_content"] = messages_payload[-1]["content"]
            return {"role": "assistant", "text": "Mock nearby response"}

        with patch.object(config, "INTERNAL_SERVICE_SECRET", "test-maps-secret"), patch(
            "backend.routers.chat.agentic_task", side_effect=fake_agentic
        ):
            res = client.post(
                "/api/chat",
                json={
                    "messages": [{"role": "user", "content": "Find cafes near me"}],
                    "user_location": {"lat": 26.912, "lng": 75.805, "accuracy": 18},
                },
                headers={
                    "X-Internal-Secret": "test-maps-secret",
                    "X-User-Id": str(ObjectId()),
                    "X-User-Role": "user",
                },
            )

        self.assertEqual(res.status_code, 200)
        self.assertEqual(observed["location"]["lat"], 26.912)
        self.assertEqual(observed["location"]["lng"], 75.805)
        self.assertIn("[User Current Location: lat=26.912, lng=75.805]", observed["last_user_content"])
        # Confirm ContextVar was cleanly reset after request finished
        self.assertIsNone(_active_user_location.get())


class TestPolylineAndProvidersRouter(unittest.TestCase):
    """Verify polyline decoding, mode normalization, compute_route geometry, and /api/providers/*."""

    def test_decode_polyline_google_reference_vector(self):
        # Official Google Encoded Polyline test vector
        encoded = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
        coords = decode_polyline(encoded)
        self.assertEqual(
            coords,
            [
                [-120.2, 38.5],
                [-120.95, 40.7],
                [-126.453, 43.252],
            ],
        )
        self.assertEqual(decode_polyline(""), [])

    def test_normalize_travel_mode_aliases(self):
        expected = {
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
            "DRIVE": "DRIVE",
            "unknown_mode": "DRIVE",
        }
        for raw, norm in expected.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_travel_mode(raw), norm)

    @patch("providers.maps.GOOGLE_MAPS_API_KEY", "test-fake-key")
    @patch("providers.maps.requests.post")
    def test_compute_route_decodes_polyline_into_geojson_linestring(self, mock_post):
        mock_res = MagicMock()
        mock_res.status_code = 200
        mock_res.json.return_value = {
            "routes": [
                {
                    "distanceMeters": 12450,
                    "duration": "1500s",
                    "description": "Amer Road",
                    "warnings": [],
                    "polyline": {"encodedPolyline": "_p~iF~ps|U_ulLnnqC_mqNvxq`@"},
                }
            ]
        }
        mock_post.return_value = mock_res

        route = compute_route(
            origin={"latitude": 26.9239, "longitude": 75.8267},
            destination={"latitude": 26.9855, "longitude": 75.8513},
            mode="walking",
        )
        self.assertEqual(route["mode"], "WALK")
        self.assertEqual(route["distance_km"], 12.4)
        self.assertEqual(route["distanceKm"], 12.4)
        self.assertEqual(route["duration_minutes"], 25)
        self.assertEqual(route["durationMin"], 25)
        self.assertEqual(
            route["geometry"],
            {
                "type": "LineString",
                "coordinates": [[-120.2, 38.5], [-120.95, 40.7], [-126.453, 43.252]],
            },
        )
        field_mask = mock_post.call_args.kwargs["headers"]["X-Goog-FieldMask"]
        self.assertIn("routes.polyline.encodedPolyline", field_mask)

    def test_providers_router_requires_auth_and_normalizes_requests(self):
        client = TestClient(app)

        # Unauthenticated calls must fail closed with 401
        self.assertEqual(client.get("/api/providers/places?q=Jaipur").status_code, 401)
        self.assertEqual(client.get("/api/providers/hotels?place=Jaipur").status_code, 401)
        self.assertEqual(client.get("/api/providers/restaurants?place=Jaipur").status_code, 401)
        self.assertEqual(client.get("/api/providers/weather?destination=Jaipur").status_code, 401)
        self.assertEqual(
            client.post("/api/providers/directions", json={"from": "A", "to": "B"}).status_code,
            401,
        )

        headers = {
            "X-Internal-Secret": "test-providers-secret",
            "X-User-Id": str(ObjectId()),
            "X-User-Role": "user",
        }
        with patch.object(config, "INTERNAL_SERVICE_SECRET", "test-providers-secret"):
            with patch("backend.routers.providers.search_places", return_value=[{"name": "Hawa Mahal"}]) as mock_sp:
                res_places = client.get("/api/providers/places?q=palace&lat=26.9&lng=75.8", headers=headers)
                self.assertEqual(res_places.status_code, 200)
                self.assertEqual(res_places.json(), {"results": [{"name": "Hawa Mahal"}]})
                mock_sp.assert_called_once_with(
                    query="palace",
                    place_type=None,
                    location={"latitude": 26.9, "longitude": 75.8},
                    max_results=5,
                )

            with patch("backend.routers.providers.search_places", return_value=[{"name": "Rambagh"}]) as mock_h:
                res_hotels = client.get("/api/providers/hotels?place=Jaipur", headers=headers)
                self.assertEqual(res_hotels.status_code, 200)
                mock_h.assert_called_once_with(query="hotels in Jaipur", place_type="hotel", max_results=5)

            with patch("backend.routers.providers.search_places", return_value=[{"name": "LMB"}]) as mock_r:
                res_rest = client.get("/api/providers/restaurants?place=Jaipur&cuisine=Rajasthani", headers=headers)
                self.assertEqual(res_rest.status_code, 200)
                mock_r.assert_called_once_with(
                    query="Rajasthani restaurants in Jaipur",
                    place_type="restaurant",
                    max_results=5,
                )

            with patch(
                "backend.routers.providers.get_weather_data",
                return_value={"location": {"name": "Jaipur"}, "current": {"temperature_c": 29}, "daily": []},
            ):
                res_weather = client.get("/api/providers/weather?destination=Jaipur&days=3", headers=headers)
                self.assertEqual(res_weather.status_code, 200)
                self.assertEqual(res_weather.json()["current"]["temperature_c"], 29)

            with patch(
                "backend.routers.providers.compute_route",
                return_value={
                    "mode": "TRANSIT",
                    "distance_km": 8.5,
                    "duration_minutes": 20,
                    "distanceKm": 8.5,
                    "durationMin": 20,
                    "geometry": {"type": "LineString", "coordinates": [[75.82, 26.92], [75.85, 26.98]]},
                },
            ) as mock_cr:
                res_dir = client.post(
                    "/api/providers/directions",
                    json={
                        "from": {"lat": 26.9239, "lng": 75.8267},
                        "to": {"lat": 26.9855, "lng": 75.8513},
                        "mode": "public_transport",
                    },
                    headers=headers,
                )
                self.assertEqual(res_dir.status_code, 200)
                self.assertEqual(res_dir.json()["geometry"]["type"], "LineString")
                mock_cr.assert_called_once_with(
                    origin={"latitude": 26.9239, "longitude": 75.8267},
                    destination={"latitude": 26.9855, "longitude": 75.8513},
                    mode="TRANSIT",
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
