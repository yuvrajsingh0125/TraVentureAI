"""
Unit tests for canonical Itinerary schema mappers and MongoDB concurrency write helpers.

Execution Runtime: Python 3.14 (.linuxenv/bin/python)
"""

from datetime import datetime, timezone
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

from backend.canonical_mapper import (
    parse_iso_date,
    serialize_canonical_trip,
    to_canonical_budget_breakdown,
    to_canonical_daily_plan_and_stops,
    to_canonical_trip_summary,
)
from backend.mongo_writes import canonical_update_one, prepare_canonical_insert


class TestCanonicalMapper(unittest.TestCase):
    def test_parse_iso_date(self):
        dt = parse_iso_date("2026-05-10")
        self.assertEqual(dt, datetime(2026, 5, 10, 0, 0, tzinfo=timezone.utc))

        dt_z = parse_iso_date("2026-05-10T14:30:00Z")
        self.assertEqual(dt_z, datetime(2026, 5, 10, 14, 30, tzinfo=timezone.utc))

        self.assertIsNone(parse_iso_date(""))
        self.assertIsNone(parse_iso_date(None))
        self.assertIsNone(parse_iso_date("not-a-date"))
        self.assertIsNone(parse_iso_date(True))

    def test_to_canonical_budget_breakdown_derives_numeric_buckets_and_budget(self):
        raw = {
            "currency": "INR",
            "totalEstimate": "25,000 INR",
            "summary": "Balanced allocation.",
            "categories": [
                {"category": "Accommodation", "estimatedAmount": "10,000 INR", "percentage": 40},
                {"category": "Local Transport", "estimatedAmount": "4,000 INR", "percentage": 16},
                {"category": "Food & Dining", "estimatedAmount": "5,000 INR", "percentage": 20},
                {"category": "Activities & Tickets", "estimatedAmount": "4,500 INR", "percentage": 18},
                {"category": "Buffer / Misc", "estimatedAmount": "1,500 INR", "percentage": 6},
            ],
        }
        bd, num_budget = to_canonical_budget_breakdown(raw, "No budget specified")
        self.assertEqual(num_budget, 25000.0)
        self.assertEqual(bd["accommodation"], 10000.0)
        self.assertEqual(bd["transport"], 4000.0)
        self.assertEqual(bd["food"], 5000.0)
        self.assertEqual(bd["activities"], 4500.0)
        self.assertEqual(bd["contingency"], 1500.0)
        self.assertEqual(bd["currency"], "INR")
        self.assertEqual(bd["totalEstimate"], "25,000 INR")
        self.assertEqual(len(bd["categories"]), 5)

        # Fallback to 0.0 when no numeric signal exists
        bd_empty, zero_budget = to_canonical_budget_breakdown(None, "No budget specified")
        self.assertEqual(zero_budget, 0.0)
        self.assertEqual(bd_empty["transport"], 0.0)
        self.assertEqual(bd_empty["contingency"], 0.0)

        # Explicit numeric budget overrides totalEstimate
        _, explicit_num = to_canonical_budget_breakdown(raw, 32000)
        self.assertEqual(explicit_num, 32000.0)

    def test_to_canonical_daily_plan_and_stops(self):
        legacy_plan = [
            {
                "dayNumber": 1,
                "dayType": "Arrival & Fort",
                "dayRole": "arrival",
                "hubArea": "Old City",
                "estimatedTravelKm": 14.5,
                "activities": [
                    {
                        "place": "Hawa Mahal",
                        "time": "10:00 AM",
                        "type": "Heritage",
                        "reason": "Iconic facade",
                        "lat": 26.9239,
                        "lng": 75.8267,
                        "geocodeSource": "google_places",
                    }
                ],
                "stops": [
                    {"place": "Chai Point", "time": "12:00 PM", "type": "Snack", "reason": "Quick break"}
                ],
            },
            {
                "dayNumber": 2,
                "hubArea": "Amer",
                "estimatedTravelKm": 22.0,
                "activities": [
                    {"place": "Amber Fort", "time": "09:00 AM", "type": "Sightseeing", "reason": "Hilltop fort"}
                ],
                "stops": [
                    {"place": "Jal Mahal Viewpoint", "time": "01:00 PM", "type": "Viewpoint"}
                ],
            },
        ]
        daily_plan, stops = to_canonical_daily_plan_and_stops(legacy_plan)
        self.assertEqual(len(daily_plan), 2)
        self.assertEqual(daily_plan[0]["day"], 1)
        self.assertEqual(daily_plan[0]["title"], "Arrival & Fort")
        self.assertEqual(daily_plan[1]["title"], "Amer")

        act0 = daily_plan[0]["activities"][0]
        self.assertEqual(act0["activity"], "Hawa Mahal")
        self.assertEqual(act0["location"], "Hawa Mahal")
        self.assertEqual(act0["category"], "Heritage")
        self.assertEqual(act0["whyThisStop"], "Iconic facade")
        self.assertEqual(act0["description"], "Iconic facade")
        self.assertEqual(act0["lat"], 26.9239)

        self.assertEqual(len(stops), 2)
        self.assertEqual(stops[0]["name"], "Chai Point")
        self.assertEqual(stops[0]["notes"], "Quick break")
        self.assertEqual(stops[0]["day"], 1)
        self.assertEqual(stops[0]["order"], 0)
        self.assertEqual(stops[1]["name"], "Jal Mahal Viewpoint")
        self.assertEqual(stops[1]["day"], 2)
        self.assertEqual(stops[1]["order"], 1)

        summary = to_canonical_trip_summary(
            daily_plan,
            route_overview={"returnDistanceKm": 10.0},
            dining_options=[{"name": "Courtyard Cafe"}, {"name": "Spice Terrace"}],
        )
        self.assertEqual(summary["totalDistance"], "36.5 km")
        self.assertEqual(summary["highlights"], ["Hawa Mahal", "Amber Fort"])
        self.assertEqual(summary["mealsIncluded"], ["Courtyard Cafe", "Spice Terrace"])

    def test_serialize_canonical_trip_sanitizes_bson_and_strips_pii(self):
        root_oid = ObjectId()
        user_oid = ObjectId()
        sub_oid_1 = ObjectId()
        sub_oid_2 = ObjectId()
        stop_oid = ObjectId()
        now = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)

        doc = {
            "_id": root_oid,
            "createdBy": user_oid,
            "title": "3-Day Jaipur Trip",
            "destination": "Jaipur",
            "origin": "Jaipur Airport",
            "startDate": now,
            "endDate": now,
            "duration": "3 Days",
            "budget": 15000,
            "status": "draft",
            "aiGenerationStatus": "completed",
            "isActive": True,
            "dailyPlan": [
                {
                    "_id": sub_oid_1,
                    "day": 1,
                    "title": "Day 1",
                    "activities": [
                        {
                            "_id": sub_oid_2,
                            "activity": "City Palace",
                            "location": "City Palace",
                            "time": "Morning",
                            "category": "Heritage",
                            "whyThisStop": "Royal museum",
                        }
                    ],
                }
            ],
            "stops": [{"_id": stop_oid, "name": "Bapu Bazaar", "notes": "", "order": 0, "day": 1}],
            "bookings": [{"userId": ObjectId(), "status": "confirmed"}],
            "favorites": [ObjectId()],
            "reviews": [{"userId": ObjectId(), "rating": 5, "comment": "Great"}],
            "createdAt": now,
            "updatedAt": now,
            "__v": 2,
        }

        summary_view = serialize_canonical_trip(doc, include_plan=False)
        self.assertEqual(summary_view["_id"], str(root_oid))
        self.assertEqual(summary_view["createdBy"], str(user_oid))
        self.assertNotIn("dailyPlan", summary_view)
        self.assertNotIn("stops", summary_view)
        for pii in ("bookings", "favorites", "reviews"):
            self.assertNotIn(pii, summary_view)

        full_view = serialize_canonical_trip(doc, include_plan=True)
        self.assertEqual(full_view["dailyPlan"][0]["_id"], str(sub_oid_1))
        self.assertEqual(full_view["dailyPlan"][0]["activities"][0]["_id"], str(sub_oid_2))
        self.assertEqual(full_view["stops"][0]["_id"], str(stop_oid))
        self.assertEqual(full_view["createdAt"], now.isoformat())
        self.assertEqual(full_view["startDate"], now.isoformat())
        self.assertEqual(full_view["__v"], 2)
        for pii in ("bookings", "favorites", "reviews"):
            self.assertNotIn(pii, full_view)


class TestMongoWrites(unittest.TestCase):
    def test_prepare_canonical_insert_defaults(self):
        doc = prepare_canonical_insert({
            "title": "2-Day Goa Trip",
            "destination": "Goa",
            "duration": "2 Days",
            "budget": "12000 INR",
        })
        self.assertEqual(doc["__v"], 0)
        self.assertIsInstance(doc["createdAt"], datetime)
        self.assertIsInstance(doc["updatedAt"], datetime)
        self.assertEqual(doc["bookings"], [])
        self.assertEqual(doc["favorites"], [])
        self.assertEqual(doc["reviews"], [])
        self.assertTrue(doc["isActive"])
        self.assertEqual(doc["budget"], 12000.0)
        self.assertEqual(doc["travelerCount"], 1)
        self.assertEqual(doc["transportMode"], "mixed")
        self.assertEqual(doc["accommodationType"], "hotel")
        self.assertEqual(doc["status"], "draft")

    def test_canonical_update_one_increments_version_and_updated_at(self):
        mock_collection = MagicMock()
        oid = ObjectId()
        canonical_update_one(
            mock_collection,
            {"_id": oid},
            set_fields={"title": "Updated Title"},
            extra_ops={"$push": {"stops": {"name": "Stop A", "order": 0}}},
            array_filters=[{"elem.activity": "X"}],
        )
        mock_collection.update_one.assert_called_once()
        args, kwargs = mock_collection.update_one.call_args
        self.assertEqual(args[0], {"_id": oid})
        update_doc = args[1]
        self.assertEqual(update_doc["$inc"]["__v"], 1)
        self.assertEqual(update_doc["$set"]["title"], "Updated Title")
        self.assertIsInstance(update_doc["$set"]["updatedAt"], datetime)
        self.assertEqual(update_doc["$push"], {"stops": {"name": "Stop A", "order": 0}})
        self.assertEqual(kwargs["array_filters"], [{"elem.activity": "X"}])


class TestAgentCanonicalMutations(unittest.TestCase):
    def test_outer_trip_sets_canonical_defaults(self):
        import ai_agent
        from backend.auth import AuthContext

        fake_oid = ObjectId()
        owner_oid = ObjectId()
        inserted_docs = []

        class FakeTrips:
            def insert_one(self, doc):
                inserted_docs.append(doc)
                return MagicMock(inserted_id=fake_oid)

        token = ai_agent._active_turn_trip_id.set(None)
        auth_token = ai_agent.set_active_auth_context(AuthContext(user_id=str(owner_oid), role="user"))
        try:
            with patch.object(ai_agent, "itineraries_collection", FakeTrips()), patch.object(
                ai_agent, "generate_itinerary", return_value="ok"
            ) as mock_gen:
                res = ai_agent.outer_trip({
                    "destination": "Kyoto",
                    "duration": 4,
                    "start_date": "2026-07-01",
                    "end_date": "2026-07-04",
                    "budget": "1500 USD",
                })
        finally:
            ai_agent.reset_active_auth_context(auth_token)
            ai_agent._active_turn_trip_id.reset(token)

        self.assertEqual(res, "ok")
        mock_gen.assert_called_once()
        self.assertEqual(len(inserted_docs), 1)
        doc = inserted_docs[0]
        self.assertEqual(doc["createdBy"], owner_oid)
        self.assertNotIn("user_id", doc)
        self.assertTrue(doc["isActive"])
        self.assertEqual(doc["title"], "4-Day Kyoto Trip")
        self.assertEqual(doc["duration"], "4 Days")
        self.assertEqual(doc["startDate"], datetime(2026, 7, 1, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(doc["endDate"], datetime(2026, 7, 4, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(doc["budget"], 1500.0)
        self.assertEqual(doc["status"], "draft")
        self.assertEqual(doc["aiGenerationStatus"], "planning")
        self.assertEqual(doc["dailyPlan"], [])
        self.assertEqual(doc["stops"], [])
        self.assertEqual(doc["bookings"], [])
        self.assertEqual(doc["favorites"], [])
        self.assertEqual(doc["reviews"], [])
        self.assertEqual(doc["__v"], 0)

    def test_update_itinerary_bounds_stops_and_protected_fields(self):
        import ai_agent
        from backend.auth import AuthContext

        oid = ObjectId()
        owner_oid = ObjectId()
        state = {
            "_id": oid,
            "createdBy": owner_oid,
            "title": "2-Day Jaipur Trip",
            "destination": "Jaipur",
            "duration": "2 Days",
            "status": "draft",
            "isActive": True,
            "dailyPlan": [
                {"day": 1, "title": "Day 1", "activities": []},
                {"day": 2, "title": "Day 2", "activities": []},
            ],
            "stops": [{"name": "Legacy Stop", "notes": "Old note", "order": 0}],
            "__v": 0,
        }

        class FakeTrips:
            def find_one(self, q):
                if q.get("_id") == oid:
                    return state
                return None

            def update_one(self, q, u, **kwargs):
                for k, v in (u.get("$set") or {}).items():
                    state[k] = v
                for k, v in (u.get("$inc") or {}).items():
                    state[k] = state.get(k, 0) + v
                return MagicMock(matched_count=1, modified_count=1)

        token = ai_agent._active_turn_trip_id.set(None)
        auth_token = ai_agent.set_active_auth_context(AuthContext(user_id=str(owner_oid), role="user"))
        try:
            with patch.object(ai_agent, "itineraries_collection", FakeTrips()):
                # Protected fields rejected
                for protected in ("createdBy", "bookings", "favorites", "reviews", "isActive", "status"):
                    err = ai_agent.update_itinerary({
                        "trip_id": str(oid),
                        "operation": "update_field",
                        "field_name": protected,
                        "field_value": "hacked",
                    })
                    self.assertEqual(err["status"], "error")

                # Out-of-range day rejected without dot-path null padding
                oob = ai_agent.update_itinerary({
                    "trip_id": str(oid),
                    "operation": "add",
                    "day_number": 9,
                    "array_target": "activities",
                    "activity_data": {"place": "Ghost Place"},
                })
                self.assertEqual(oob["status"], "error")

                # Canonical activity add / modify / remove
                add_act = ai_agent.update_itinerary({
                    "trip_id": str(oid),
                    "operation": "add",
                    "day_number": 1,
                    "array_target": "activities",
                    "activity_data": {"place": "Hawa Mahal", "time": "09:00 AM", "type": "Heritage", "reason": "Must see"},
                })
                self.assertEqual(add_act["status"], "success")
                act = state["dailyPlan"][0]["activities"][0]
                self.assertEqual(act["activity"], "Hawa Mahal")
                self.assertEqual(act["location"], "Hawa Mahal")
                self.assertEqual(act["category"], "Heritage")
                self.assertEqual(act["whyThisStop"], "Must see")
                self.assertEqual(act["description"], "Must see")

                # Top-level stops add + legacy stop modify + remove with monotonic order
                add_stop = ai_agent.update_itinerary({
                    "trip_id": str(oid),
                    "operation": "add",
                    "day_number": 2,
                    "array_target": "stops",
                    "activity_data": {"place": "Chai Point", "reason": "Tea break", "time": "04:00 PM"},
                })
                self.assertEqual(add_stop["status"], "success")
                self.assertEqual(len(state["stops"]), 2)
                self.assertEqual(state["stops"][1]["name"], "Chai Point")
                self.assertEqual(state["stops"][1]["notes"], "Tea break")
                self.assertEqual(state["stops"][1]["day"], 2)
                self.assertEqual([s["order"] for s in state["stops"]], [0, 1])

                mod_legacy = ai_agent.update_itinerary({
                    "trip_id": str(oid),
                    "operation": "modify",
                    "day_number": 1,
                    "array_target": "stops",
                    "place": "Legacy Stop",
                    "activity_data": {"reason": "Updated note"},
                })
                self.assertEqual(mod_legacy["status"], "success")
                self.assertEqual(state["stops"][0]["notes"], "Updated note")

                rem_legacy = ai_agent.update_itinerary({
                    "trip_id": str(oid),
                    "operation": "remove",
                    "day_number": 1,
                    "array_target": "stops",
                    "place": "Legacy Stop",
                })
                self.assertEqual(rem_legacy["status"], "success")
                self.assertEqual(len(state["stops"]), 1)
                self.assertEqual(state["stops"][0]["order"], 0)
                self.assertGreaterEqual(state["__v"], 4)

                # Dot-path bypasses, operator keys, whitespace, and non-allowlisted fields rejected
                for bad_field in (
                    "bookings.0.status",
                    "dailyPlan.99",
                    "$set",
                    "createdBy.id",
                    "_id",
                    "foo bar",
                    "aiGenerationStatus",
                    "recommendedStays",
                    "unknownField",
                ):
                    bad_res = ai_agent.update_itinerary({
                        "trip_id": str(oid),
                        "operation": "update_field",
                        "field_name": bad_field,
                        "field_value": "bad",
                    })
                    self.assertEqual(bad_res["status"], "error", f"Expected error for {bad_field}")

                # Allowlisted editable field succeeds
                ok_res = ai_agent.update_itinerary({
                    "trip_id": str(oid),
                    "operation": "update_field",
                    "field_name": "title",
                    "field_value": "Renamed Jaipur Trip",
                })
                self.assertEqual(ok_res["status"], "success")
                self.assertEqual(state["title"], "Renamed Jaipur Trip")
        finally:
            ai_agent.reset_active_auth_context(auth_token)
            ai_agent._active_turn_trip_id.reset(token)

    def test_build_stay_hubs_filters_blank_hotel_names(self):
        import ai_agent

        day_clusters = [
            {"dayNumber": 1, "hubArea": "Jaipur", "centroid": {"lat": 26.91, "lng": 75.81}},
            {"dayNumber": 2, "hubArea": "Jaipur", "centroid": {"lat": 26.92, "lng": 75.82}},
        ]
        mock_hotels = [
            {"name": None, "location": {"latitude": 26.91, "longitude": 75.81}},
            {"name": "   ", "location": {"latitude": 26.91, "longitude": 75.81}},
            {"name": "Heritage Haveli", "location": {"latitude": 26.915, "longitude": 75.815}, "rating": 4.6},
        ]
        with patch("ai_agent.search_places", return_value=mock_hotels):
            hubs = ai_agent._build_stay_hubs(day_clusters, "Jaipur")
        self.assertEqual(len(hubs), 1)
        self.assertEqual([h["name"] for h in hubs[0]["hotels"]], ["Heritage Haveli"])

    def test_patch_trip_plan_with_legacy_trip_plan_clears_stale_stops(self):
        from fastapi.testclient import TestClient
        import config
        from backend.main import app

        owner_oid = ObjectId()
        trip_oid = ObjectId()
        trip_doc = {
            "_id": trip_oid,
            "createdBy": owner_oid,
            "title": "Stops Clear Test",
            "destination": "Jaipur",
            "duration": "1 Days",
            "status": "draft",
            "isActive": True,
            "dailyPlan": [{"day": 1, "title": "Day 1", "activities": []}],
            "stops": [{"name": "Old Stop", "notes": "", "order": 0, "day": 1}],
            "__v": 0,
        }

        class FakeTrips:
            def find_one(self, q):
                return dict(trip_doc) if q.get("_id") == trip_oid else None

            def update_one(self, q, u, **kwargs):
                for k, v in (u.get("$set") or {}).items():
                    trip_doc[k] = v
                for k, v in (u.get("$inc") or {}).items():
                    trip_doc[k] = trip_doc.get(k, 0) + v
                return MagicMock(matched_count=1, modified_count=1)

        client = TestClient(app)
        with (
            patch.object(config, "INTERNAL_SERVICE_SECRET", "test-clear-stops-secret"),
            patch("backend.routers.trips.itineraries_collection", FakeTrips()),
        ):
            res = client.patch(
                f"/api/trips/{trip_oid}/plan",
                json={
                    "tripPlan": [
                        {
                            "dayNumber": 1,
                            "dayType": "Day 1",
                            "activities": [{"place": "City Palace"}],
                            "stops": [],
                        }
                    ]
                },
                headers={
                    "X-Internal-Secret": "test-clear-stops-secret",
                    "X-User-Id": str(owner_oid),
                    "X-User-Role": "user",
                },
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["stops"], [])
        self.assertEqual(trip_doc["stops"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
