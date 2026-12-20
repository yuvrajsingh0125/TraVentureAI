"""
Unit and API tests for:
- Place-first distance clustering & start-to-end return loop ordering
- Distance-triggered Stay Hubs (>= 25 km shift) & separate zone Dining Options
- Full multi-day duration enforcement (>3 days) & Budget Breakdown persistence
- Chat-turn active_trip_id synchronization & get_itinerary(trip_id=...)
- Persistent MongoDB geocode_cache, Google Places tier, and trip_id write-back

Execution Runtime: Python 3.14 (.linuxenv/bin/python)
"""

import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("MONGO_DB_NAME", "traventure_test")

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
from backend.auth import AuthContext
from backend.main import app
from backend.routers.geocode import _GEOCODE_CACHE, _NEGATIVE_CACHE
from databases import geocode_cache_collection, itineraries_collection
from ai_agent import (
    _active_turn_trip_id,
    _build_route_overview,
    _build_stay_hubs,
    _cluster_places_into_days,
    _order_places_round_trip,
    _parse_duration_days,
    generate_itinerary,
    get_itinerary,
    registry,
    reset_active_auth_context,
    set_active_auth_context,
)

TEST_INTERNAL_SECRET = "test-phase3-planner-secret"


def _mock_place(name, lat, lng, addr="Jaipur, Rajasthan, India", rating=4.5, price="$"):
    return {
        "id": f"id_{name.lower().replace(' ', '_')}",
        "name": name,
        "address": addr,
        "location": {"latitude": lat, "longitude": lng},
        "rating": rating,
        "price_level": price,
        "google_maps_url": f"https://maps.google.com/?q={name}",
    }


class TestPlannerClusteringAndStays(unittest.TestCase):
    def test_parse_duration_days(self):
        self.assertEqual(_parse_duration_days(6), 6)
        self.assertEqual(_parse_duration_days("5 days"), 5)
        self.assertEqual(_parse_duration_days(0), 1)
        self.assertEqual(_parse_duration_days(99), 21)

    def test_round_trip_clustering_all_days_and_stay_hub_shift(self):
        # Mix compact city sights (around 26.91, 75.81) + a far scenic hub (~110 km away near Ajmer/Pushkar)
        places = [
            _mock_place("Hawa Mahal", 26.9239, 75.8267, "Badi Choupad, Jaipur, Rajasthan"),
            _mock_place("City Palace", 26.9258, 75.8237, "Jaleb Chowk, Jaipur, Rajasthan"),
            _mock_place("Amber Fort", 26.9855, 75.8513, "Amer, Jaipur, Rajasthan"),
            _mock_place("Pushkar Lake", 26.4873, 74.5540, "Pushkar, Ajmer, Rajasthan"),
            _mock_place("Brahma Temple", 26.4877, 74.5471, "Pushkar, Ajmer, Rajasthan"),
            _mock_place("Albert Hall", 26.9116, 75.8195, "Ram Niwas Garden, Jaipur, Rajasthan"),
        ]
        anchor = {"lat": 26.9196, "lng": 75.7878, "name": "Jaipur Junction"}
        ordered = _order_places_round_trip(places, anchor=anchor)
        self.assertEqual(len(ordered), 6)

        days = _cluster_places_into_days(ordered, duration=5, destination="Rajasthan", anchor=anchor)
        self.assertEqual(len(days), 5)
        self.assertEqual([d["dayNumber"] for d in days], [1, 2, 3, 4, 5])
        self.assertTrue(all(d["estimatedTravelKm"] is not None for d in days))
        self.assertEqual(days[0]["dayRole"], "arrival")
        self.assertEqual(days[-1]["dayRole"], "return")

        with patch("ai_agent.search_places", return_value=[_mock_place("Heritage Inn", 26.91, 75.81, rating=4.4)]):
            stays = _build_stay_hubs(days, "Rajasthan", stay_shift_km=25.0)
        # Moving ~115 km to Pushkar and back should produce >= 2 stay hubs with >= 25 km shift explanation
        self.assertGreaterEqual(len(stays), 2)
        self.assertTrue(any((h.get("distanceFromPreviousKm") or 0) >= 25.0 for h in stays))

        overview = _build_route_overview(days, anchor, "Jaipur Junction", "Rajasthan")
        self.assertIsNotNone(overview["returnDistanceKm"])
        self.assertTrue(overview["returnGuidance"])

    @patch("ai_agent.openai_client")
    @patch("ai_agent.search_places")
    def test_generate_itinerary_enforces_five_days_budget_dining_stays(self, mock_search, mock_openai):
        fake_attractions = [
            _mock_place(f"Attraction {i}", 26.90 + i * 0.01, 75.80 + i * 0.01) for i in range(1, 7)
        ]
        fake_hotels = [_mock_place("Test Palace Hotel", 26.91, 75.80, price="$$")]
        fake_dining = [_mock_place("Local Courtyard Cafe", 26.92, 75.81, price="$")]

        def search_side_effect(query, place_type=None, location=None, max_results=5):
            if place_type == "hotel":
                return fake_hotels
            if place_type == "restaurant":
                return fake_dining
            return fake_attractions

        mock_search.side_effect = search_side_effect

        # Intentionally return ONLY 2 days from the mocked LLM to verify duration=5 repair!
        llm_json = json.dumps({
            "description": "5-day clustered Jaipur loop with easy return.",
            "tripPlan": [
                {"dayNumber": 1, "dayType": "Arrival", "activities": [{"place": "Attraction 1", "time": "Morning", "type": "Sightseeing", "reason": "Easy start"}], "stops": []},
                {"dayNumber": 2, "dayType": "Heritage", "activities": [{"place": "Attraction 2", "time": "Afternoon", "type": "Culture", "reason": "Local cluster"}], "stops": []},
            ],
            "budgetBreakdown": {
                "currency": "INR",
                "totalEstimate": "25,000 INR",
                "summary": "Balanced mid-range budget.",
                "categories": [
                    {"category": "Accommodation", "estimatedAmount": "10,000 INR", "percentage": 40, "notes": "4 nights"},
                    {"category": "Food & Dining", "estimatedAmount": "5,000 INR", "percentage": 20, "notes": "Cafes & local meals"},
                ],
            },
        })
        mock_openai.chat.completions.create.return_value = SimpleNamespace(
            model_dump_json=lambda indent=2: json.dumps({"choices": [{"message": {"content": llm_json}}]})
        )

        owner_oid = ObjectId()
        created = itineraries_collection.insert_one({
            "createdBy": owner_oid,
            "isActive": True,
            "title": "5-Day Test Loop",
            "destination": "Jaipur",
            "origin": "Jaipur Airport",
            "duration": "5 Days",
            "budget": 25000,
            "status": "draft",
            "aiGenerationStatus": "planning",
            "dailyPlan": [],
            "stops": [],
            "__v": 0,
        })
        tid = str(created.inserted_id)
        token = _active_turn_trip_id.set(None)
        auth_token = set_active_auth_context(AuthContext(user_id=str(owner_oid), role="user"))
        try:
            msg = generate_itinerary(tid, {"destination": "Jaipur", "duration": 5, "origin": "Jaipur Airport", "budget": "25000 INR"})
            self.assertIn("5 days", msg)

            client = TestClient(app)
            with patch.object(config, "INTERNAL_SERVICE_SECRET", TEST_INTERNAL_SECRET):
                res = client.get(
                    f"/api/trips/{tid}",
                    headers={
                        "X-Internal-Secret": TEST_INTERNAL_SECRET,
                        "X-User-Id": str(owner_oid),
                        "X-User-Role": "user",
                    },
                )
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertEqual(len(body["dailyPlan"]), 5)
            self.assertEqual([d["day"] for d in body["dailyPlan"]], [1, 2, 3, 4, 5])
            self.assertEqual(body["duration"], "5 Days")
            self.assertEqual(body["status"], "draft")
            self.assertEqual(body["aiGenerationStatus"], "completed")
            self.assertEqual(body["budget"], 25000.0)
            self.assertIn("budgetBreakdown", body)
            self.assertEqual(body["budgetBreakdown"]["totalEstimate"], "25,000 INR")
            self.assertEqual(body["budgetBreakdown"]["accommodation"], 10000.0)
            self.assertEqual(body["budgetBreakdown"]["food"], 5000.0)
            self.assertTrue(len(body.get("tripSummary", {}).get("highlights", [])) >= 1)
            self.assertTrue(len(body.get("diningOptions", [])) >= 1)
            self.assertTrue(len(body.get("recommendedStays", [])) >= 1)
            self.assertIn("routeOverview", body)
            # Inline coordinates must be pre-saved on activities so Map loads instantly
            self.assertIsNotNone(body["dailyPlan"][0]["activities"][0].get("lat"))
        finally:
            reset_active_auth_context(auth_token)
            _active_turn_trip_id.reset(token)
            itineraries_collection.delete_one({"_id": created.inserted_id})


class TestChatTripSyncAndGeocodePersistence(unittest.TestCase):
    def test_get_itinerary_by_trip_id_and_chat_response_returns_active_trip_id(self):
        self.assertIn("trip_id", registry["get_itinerary"]["schema"]["function"]["parameters"]["properties"])
        owner_oid = ObjectId()
        created = itineraries_collection.insert_one({
            "createdBy": owner_oid,
            "isActive": True,
            "title": "Targeted Lookup Trip",
            "destination": "Udaipur",
            "duration": "4 Days",
            "status": "draft",
            "dailyPlan": [],
        })
        tid = str(created.inserted_id)
        auth_headers = {
            "X-Internal-Secret": TEST_INTERNAL_SECRET,
            "X-User-Id": str(owner_oid),
            "X-User-Role": "user",
        }
        try:
            token = _active_turn_trip_id.set(None)
            auth_token = set_active_auth_context(AuthContext(user_id=str(owner_oid), role="user"))
            try:
                text = get_itinerary({"trip_id": tid})
                self.assertIn("Targeted Lookup Trip", text)
                self.assertEqual(_active_turn_trip_id.get(), tid)
            finally:
                reset_active_auth_context(auth_token)
                _active_turn_trip_id.reset(token)

            client = TestClient(app)

            def fake_agentic(payload):
                _active_turn_trip_id.set(tid)
                return {"role": "assistant", "text": "Loaded Udaipur itinerary."}

            with patch.object(config, "INTERNAL_SERVICE_SECRET", TEST_INTERNAL_SECRET), patch(
                "backend.routers.chat.agentic_task", side_effect=fake_agentic
            ):
                res = client.post(
                    "/api/chat",
                    json={"messages": [{"role": "user", "content": "Show Udaipur trip"}]},
                    headers=auth_headers,
                )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["active_trip_id"], tid)
            self.assertIsNone(_active_turn_trip_id.get())
        finally:
            itineraries_collection.delete_one({"_id": created.inserted_id})

    @patch("backend.routers.geocode.GOOGLE_MAPS_API_KEY", "test-fake-key")
    @patch("backend.routers.geocode.search_places")
    def test_batch_geocode_writes_back_to_trip_and_mongo_cache(self, mock_search):
        _GEOCODE_CACHE.clear()
        _NEGATIVE_CACHE.clear()
        test_place = "Test Amber Citadel"
        mock_search.side_effect = lambda query, location=None, max_results=1: (
            [_mock_place(test_place, 26.9855, 75.8513)] if "amber" in query.lower() else []
        )

        owner_oid = ObjectId()
        created = itineraries_collection.insert_one({
            "createdBy": owner_oid,
            "isActive": True,
            "title": "Geocode Writeback Trip",
            "destination": "Jaipur",
            "duration": "2 Days",
            "status": "draft",
            "aiGenerationStatus": "completed",
            "dailyPlan": [
                {"day": 1, "title": "Day 1", "activities": [{"activity": test_place, "location": test_place}]}
            ],
            "stops": [],
            "__v": 0,
        })
        tid = str(created.inserted_id)
        cache_key = f"{test_place}::Jaipur".lower()
        try:
            client = TestClient(app)
            with patch.object(config, "INTERNAL_SERVICE_SECRET", TEST_INTERNAL_SECRET):
                res = client.post(
                    "/api/geocode/batch",
                    json={"places": [test_place], "destination": "Jaipur", "trip_id": tid},
                    headers={
                        "X-Internal-Secret": TEST_INTERNAL_SECRET,
                        "X-User-Id": str(owner_oid),
                        "X-User-Role": "user",
                    },
                )
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["results"][test_place]["source"], "google_places")

            updated = itineraries_collection.find_one({"_id": created.inserted_id})
            act = updated["dailyPlan"][0]["activities"][0]
            self.assertAlmostEqual(act["lat"], 26.9855, places=4)
            self.assertEqual(act["geocodeSource"], "google_places")
            self.assertEqual(updated["__v"], 1)
            self.assertIsNotNone(geocode_cache_collection.find_one({"key": cache_key}))
        finally:
            itineraries_collection.delete_one({"_id": created.inserted_id})
            geocode_cache_collection.delete_one({"key": cache_key})


if __name__ == "__main__":
    unittest.main(verbosity=2)
