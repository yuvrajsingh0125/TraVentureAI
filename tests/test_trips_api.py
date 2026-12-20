"""
Automated API tests for Trip Deletion Lifecycle in TraVentureAI.
Milestone 2: R2 Acceptance Criteria.

Execution Runtime: Python 3.14 (in .linuxenv/bin/python)
Framework: Python standard library unittest + fastapi.testclient.TestClient
Database: MongoDB Atlas (itineraries collection, isolated via MONGO_DB_NAME=traventure_test) with safe ephemeral test fixtures
"""

import os
import sys
import unittest
import uuid
from datetime import datetime, timezone
from bson import ObjectId

os.environ.setdefault("MONGO_DB_NAME", "traventure_test")

# Ensure repository root is on sys.path robustly
cur = os.path.abspath(os.path.dirname(__file__))
while cur and cur != os.path.dirname(cur):
    if os.path.exists(os.path.join(cur, "backend")):
        if cur not in sys.path:
            sys.path.insert(0, cur)
        break
    cur = os.path.dirname(cur)

from fastapi.testclient import TestClient
import config
from backend.main import app
from databases import itineraries_collection

TEST_INTERNAL_SECRET = "test-phase3-internal-secret"


class TestTripsAPIDelete(unittest.TestCase):
    """
    Test suite verifying the DELETE /api/trips/{trip_id} lifecycle,
    including successful deletion, idempotency, non-existent 404 handling,
    malformed 400 validation, and Atlas database consistency.
    """

    @classmethod
    def setUpClass(cls):
        """Initialize FastAPI TestClient and verify Atlas DB connectivity."""
        cls._prev_secret = config.INTERNAL_SERVICE_SECRET
        config.INTERNAL_SERVICE_SECRET = TEST_INTERNAL_SECRET
        cls.test_user_id = str(ObjectId())
        cls.auth_headers = {
            "X-Internal-Secret": TEST_INTERNAL_SECRET,
            "X-User-Id": cls.test_user_id,
            "X-User-Role": "user",
        }
        cls.client = TestClient(app)
        # Verify MongoDB connection is active
        try:
            itineraries_collection.count_documents({})
        except Exception as e:
            raise RuntimeError(f"Failed to connect to MongoDB Atlas for test suite: {e}")

    @classmethod
    def tearDownClass(cls):
        """Safety cleanup: delete any orphaned test trips created by this test runner."""
        config.INTERNAL_SERVICE_SECRET = cls._prev_secret
        try:
            itineraries_collection.delete_many({"title": {"$regex": r"^__test_trip_delete_"}})
        except Exception as e:
            print(f"[Warning] Failed to clean up residual test trips in tearDownClass: {e}")

    def setUp(self):
        """Create a dedicated ephemeral test trip document in MongoDB Atlas for each test."""
        self.unique_id = uuid.uuid4().hex[:12]
        self.test_title = f"__test_trip_delete_{self.unique_id}__"
        self.test_doc = {
            "createdBy": ObjectId(self.test_user_id),
            "isActive": True,
            "title": self.test_title,
            "destination": "Test Desert Oasis",
            "duration": "1 Days",
            "budget": 500,
            "status": "draft",
            "aiGenerationStatus": "planning",
            "description": "Ephemeral trip fixture for automated delete lifecycle verification.",
            "dailyPlan": [
                {
                    "day": 1,
                    "title": "Arrival & Exploration",
                    "activities": [
                        {
                            "activity": "Oasis Dunes",
                            "location": "Oasis Dunes",
                            "time": "10:00 AM",
                            "category": "Adventure",
                            "whyThisStop": "Test fixture activity",
                            "description": "Test fixture activity",
                        }
                    ],
                }
            ],
            "stops": [
                {
                    "name": "Oasis Basecamp",
                    "notes": "",
                    "order": 0,
                    "day": 1,
                    "time": "01:00 PM",
                    "type": "Lunch",
                }
            ],
            "createdAt": datetime.now(timezone.utc),
            "updatedAt": datetime.now(timezone.utc),
            "__v": 0,
        }
        res = itineraries_collection.insert_one(self.test_doc)
        self.test_trip_id = str(res.inserted_id)

    def tearDown(self):
        """Ensure test trip is deleted from MongoDB Atlas even if test assertions fail."""
        try:
            if hasattr(self, 'test_trip_id') and ObjectId.is_valid(self.test_trip_id):
                itineraries_collection.delete_one({"_id": ObjectId(self.test_trip_id)})
        except Exception as e:
            print(f"[Warning] Failed to clean up test trip {getattr(self, 'test_trip_id', None)}: {e}")

    def test_delete_trip_success(self):
        """
        Verify DELETE /api/trips/{trip_id} removes a valid trip:
        1. Returns HTTP 200 with status 'ok' and deleted_id matching the target.
        2. Subsequent GET /api/trips/{trip_id} returns HTTP 404 with detail 'Trip not found'.
        3. Direct MongoDB query confirms the document is deleted from the database.
        """
        # 1. Execute DELETE
        response = self.client.delete(f"/api/trips/{self.test_trip_id}", headers=self.auth_headers)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data.get("status"), "ok")
        self.assertEqual(data.get("deleted_id"), self.test_trip_id)
        self.assertIn("deleted successfully", data.get("message", "").lower())

        # 2. Subsequent GET must return 404
        get_res = self.client.get(f"/api/trips/{self.test_trip_id}", headers=self.auth_headers)
        self.assertEqual(get_res.status_code, 404)
        get_data = get_res.json()
        self.assertEqual(get_data.get("detail"), "Trip not found")

        # 3. Direct DB query must confirm deletion
        doc = itineraries_collection.find_one({"_id": ObjectId(self.test_trip_id)})
        self.assertIsNone(doc, f"Trip document {self.test_trip_id} still exists in MongoDB Atlas")

    def test_delete_trip_not_found(self):
        """
        Verify DELETE with a valid ObjectId that does not exist in the collection:
        1. Returns HTTP 404.
        2. Error detail is 'Trip not found'.
        """
        # Ensure ObjectId does not exist in collection
        non_existent_id = "507f1f77bcf86cd799439011"
        itineraries_collection.delete_one({"_id": ObjectId(non_existent_id)})

        response = self.client.delete(f"/api/trips/{non_existent_id}", headers=self.auth_headers)
        self.assertEqual(response.status_code, 404)
        data = response.json()
        self.assertEqual(data.get("detail"), "Trip not found")

    def test_delete_trip_repeat(self):
        """
        Verify idempotency / lifecycle safety of repeated DELETE:
        1. First DELETE succeeds (200).
        2. Second DELETE on the same ID returns HTTP 404 ('Trip not found').
        """
        # First DELETE
        res1 = self.client.delete(f"/api/trips/{self.test_trip_id}", headers=self.auth_headers)
        self.assertEqual(res1.status_code, 200)

        # Second DELETE (repeated)
        res2 = self.client.delete(f"/api/trips/{self.test_trip_id}", headers=self.auth_headers)
        self.assertEqual(res2.status_code, 404)
        data = res2.json()
        self.assertEqual(data.get("detail"), "Trip not found")

    def test_delete_trip_invalid_id(self):
        """
        Verify DELETE with malformed or non-ObjectId strings:
        1. Returns HTTP 400.
        2. Error detail is 'Invalid trip_id format'.
        """
        malformed_ids = [
            "invalid-id-123",
            "12345",
            "None",
            "!@#$%^&*",
            "6ac29496",  # Truncated 8 hex chars
            "507f1f77bcf86cd79943901z",  # 24 chars but non-hex 'z'
            "   ",
        ]
        for bad_id in malformed_ids:
            with self.subTest(bad_id=bad_id):
                response = self.client.delete(f"/api/trips/{bad_id}", headers=self.auth_headers)
                self.assertEqual(
                    response.status_code,
                    400,
                    f"Expected 400 for bad_id='{bad_id}', got {response.status_code}: {response.text}",
                )
                data = response.json()
                self.assertEqual(data.get("detail"), "Invalid trip_id format")

    def test_list_trips_excludes_deleted(self):
        """
        Verify that after deletion, the trip is excluded from GET /api/trips summary list.
        """
        # Prior to deletion, trip must appear in list
        list_before = self.client.get("/api/trips", headers=self.auth_headers).json()
        self.assertTrue(
            any(t["_id"] == self.test_trip_id for t in list_before),
            "Test trip not found in GET /api/trips prior to deletion",
        )

        # Delete the trip
        del_res = self.client.delete(f"/api/trips/{self.test_trip_id}", headers=self.auth_headers)
        self.assertEqual(del_res.status_code, 200)

        # After deletion, trip must be omitted from list
        list_after = self.client.get("/api/trips", headers=self.auth_headers).json()
        self.assertFalse(
            any(t["_id"] == self.test_trip_id for t in list_after),
            "Deleted trip still present in GET /api/trips summary list",
        )

    def test_update_trip_plan_success(self):
        """Verify PATCH /api/trips/{id}/plan persists added, edited, and reordered canonical items."""
        updated_plan = [
            {
                "dayNumber": 1,
                "dayType": "Inline Edited Day",
                "activities": [
                    {"place": "Added Activity B", "time": "02:00 PM", "type": "Sightseeing", "reason": "Great view"},
                    {"place": "Test Activity", "time": "11:00 AM", "type": "Test"},
                ],
                "stops": [{"place": "Corner Cafe", "time": "04:00 PM", "type": "Snack"}],
            }
        ]
        res = self.client.patch(
            f"/api/trips/{self.test_trip_id}/plan",
            json={"tripPlan": updated_plan},
            headers=self.auth_headers,
        )
        self.assertEqual(res.status_code, 200, f"Expected 200, got {res.status_code}: {res.text}")
        data = res.json()
        self.assertEqual(len(data["dailyPlan"]), 1)
        self.assertEqual(data["dailyPlan"][0]["activities"][0]["activity"], "Added Activity B")
        self.assertEqual(data["stops"][0]["name"], "Corner Cafe")
        self.assertEqual(data["duration"], "1 Days")
        self.assertEqual(data["__v"], 1)

        # Confirm persistence in MongoDB
        fetched = self.client.get(f"/api/trips/{self.test_trip_id}", headers=self.auth_headers).json()
        self.assertEqual(fetched["dailyPlan"][0]["title"], "Inline Edited Day")

    def test_update_trip_plan_invalid_and_not_found(self):
        """Verify PATCH /api/trips/{id}/plan handles malformed IDs and missing documents cleanly."""
        bad_res = self.client.patch("/api/trips/invalid-id/plan", json={"tripPlan": []}, headers=self.auth_headers)
        self.assertEqual(bad_res.status_code, 400)

        missing_oid = str(ObjectId())
        missing_res = self.client.patch(
            f"/api/trips/{missing_oid}/plan",
            json={"tripPlan": []},
            headers=self.auth_headers,
        )
        self.assertEqual(missing_res.status_code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
