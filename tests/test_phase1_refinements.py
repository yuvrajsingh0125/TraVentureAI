"""Targeted unit tests for Phase 1 standalone baseline refinements."""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from bson import ObjectId
from fastapi.testclient import TestClient

import ai_agent
import config
from backend.auth import AuthContext, create_access_token
from backend.main import app
from providers.maps import compute_route
from providers.weather import geocode_location

TEST_JWT_SECRET = "traventure-unit-test-jwt-secret-32-bytes-min"


class TestPhase1Refinements(unittest.TestCase):
    @patch("providers.weather.requests.get")
    def test_geocode_location_no_retry_on_empty_200_and_skips_blank_comma_prefix(self, mock_get):
        mock_res = MagicMock()
        mock_res.status_code = 200
        mock_res.json.return_value = {}
        mock_get.return_value = mock_res

        res = geocode_location("   ,   ")
        self.assertIn("error", res)
        self.assertEqual(mock_get.call_count, 1)

    @patch("providers.maps.GOOGLE_MAPS_API_KEY", "test-fake-key")
    @patch("providers.maps.requests.post")
    def test_compute_route_parses_fractional_seconds(self, mock_post):
        mock_res = MagicMock()
        mock_res.status_code = 200
        mock_res.json.return_value = {
            "routes": [
                {
                    "distanceMeters": 10000,
                    "duration": "1912.5s",
                    "description": "NH 48",
                    "warnings": [],
                }
            ]
        }
        mock_post.return_value = mock_res

        route = compute_route("A", "B")
        self.assertEqual(route["duration_minutes"], 32)
        self.assertEqual(route["distance_km"], 10.0)

    def test_geocode_batch_validates_trip_id(self):
        client = TestClient(app)
        with patch.object(config, "JWT_SECRET", TEST_JWT_SECRET):
            token, _ = create_access_token(str(ObjectId()), "phase1@example.com")
            headers = {"Authorization": f"Bearer {token}"}
            res_bad = client.post(
                "/api/geocode/batch",
                json={"places": ["Hawa Mahal"], "destination": "Jaipur", "trip_id": "bad-id"},
                headers=headers,
            )
            self.assertEqual(res_bad.status_code, 400)

            with patch("backend.routers.geocode.trips_collection") as mock_trips:
                mock_trips.find_one.return_value = None
                res_missing = client.post(
                    "/api/geocode/batch",
                    json={"places": ["Hawa Mahal"], "destination": "Jaipur", "trip_id": str(ObjectId())},
                    headers=headers,
                )
                self.assertEqual(res_missing.status_code, 404)

    def test_stay_hubs_filters_blank_hotels_and_no_fabricated_nightly_rates(self):
        day_clusters = [
            {"dayNumber": 1, "hubArea": "Jaipur", "centroid": {"lat": 26.91, "lng": 75.81}},
            {"dayNumber": 2, "hubArea": "Jaipur", "centroid": {"lat": 26.92, "lng": 75.82}},
        ]
        mock_hotels = [
            {"name": None, "location": {"latitude": 26.91, "longitude": 75.81}},
            {"name": "   ", "location": {"latitude": 26.91, "longitude": 75.81}},
            {
                "name": "Heritage Haveli",
                "location": {"latitude": 26.915, "longitude": 75.815},
                "rating": 4.6,
                "price_level": "$$",
                "google_maps_url": "https://maps.google.com/?cid=1",
            },
        ]
        with patch("ai_agent.search_places", return_value=mock_hotels):
            hubs = ai_agent._build_stay_hubs(day_clusters, "Jaipur")
        self.assertEqual(len(hubs), 1)
        hotels = hubs[0]["hotels"]
        self.assertEqual([h["name"] for h in hotels], ["Heritage Haveli"])
        self.assertEqual(hotels[0]["priceLevel"], "$$")
        self.assertNotIn("nightlyRate", hotels[0])

    def test_update_itinerary_rejects_oob_day_and_dot_path_fields(self):
        oid = ObjectId()
        owner_id = str(ObjectId())
        doc = {
            "_id": oid,
            "user_id": owner_id,
            "title": "Jaipur",
            "tripPlan": [{"dayNumber": 1, "activities": [], "stops": []}],
        }
        auth_tok = ai_agent.set_active_auth_context(AuthContext(user_id=owner_id, email="phase1@example.com"))
        tok = ai_agent._active_turn_trip_id.set(None)
        try:
            with patch("ai_agent.trips_collection") as mock_trips:
                mock_trips.find_one.return_value = doc
                oob = ai_agent.update_itinerary({
                    "trip_id": str(oid),
                    "operation": "add",
                    "day_number": 5,
                    "array_target": "activities",
                    "activity_data": {"place": "Ghost"},
                })
                self.assertEqual(oob["status"], "error")

                bad_field = ai_agent.update_itinerary({
                    "trip_id": str(oid),
                    "operation": "update_field",
                    "field_name": "tripPlan.0",
                    "field_value": "hack",
                })
                self.assertEqual(bad_field["status"], "error")
        finally:
            ai_agent._active_turn_trip_id.reset(tok)
            ai_agent.reset_active_auth_context(auth_tok)

    def test_lifespan_startup_indexes_and_clean_shutdown(self):
        with (
            patch("backend.main.mongo_client") as mock_client,
            patch("backend.main.sessions_collection") as mock_sess,
            patch("backend.main.trips_collection") as mock_trips,
            patch("backend.main.geocode_cache_collection") as mock_geo,
        ):
            with TestClient(app) as client:
                res = client.get("/health")
                self.assertEqual(res.status_code, 200)
            mock_client.admin.command.assert_called_once_with("ping")
            mock_sess.create_index.assert_any_call("id", unique=True)
            mock_trips.create_index.assert_called_once()
            mock_geo.create_index.assert_called_once_with("key", unique=True)
            mock_client.close.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
