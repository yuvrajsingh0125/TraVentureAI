"""
Automated API tests for Server-Side Session Persistence in TraVentureAI.
Milestone 3: R3 Acceptance Criteria.

Execution Runtime: Python 3.14 (in .linuxenv/bin/python)
Framework: Python standard library unittest + fastapi.testclient.TestClient
Database: MongoDB Atlas (ai_sessions collection, isolated via MONGO_DB_NAME=traventure_test) with safe ephemeral test fixtures
"""

import os
import sys
import unittest
import uuid
from datetime import datetime, timezone

os.environ.setdefault("MONGO_DB_NAME", "traventure_test")

# Ensure repository root is on sys.path robustly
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
from databases import sessions_collection

TEST_INTERNAL_SECRET = "test-phase3-internal-secret"


class TestSessionsAPI(unittest.TestCase):
    """
    Test suite verifying the Server-Side Session Persistence API lifecycle:
    - POST /api/sessions: creation and upsert updates in MongoDB Atlas
    - GET /api/sessions: listing sessions, sorted by updatedAt descending
    - GET /api/sessions/{session_id}: single session retrieval and 404 handling
    - DELETE /api/sessions/{session_id}: deletion lifecycle, idempotency, and 404 handling
    """

    @classmethod
    def setUpClass(cls):
        """Initialize FastAPI TestClient, verify Atlas DB connectivity, and purge test remnants."""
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
            sessions_collection.count_documents({})
        except Exception as e:
            raise RuntimeError(f"Failed to connect to MongoDB Atlas for sessions test suite: {e}")

        # Clean up any leftover test sessions matching test pattern
        try:
            sessions_collection.delete_many({"id": {"$regex": r"^__test_session_"}})
        except Exception as e:
            print(f"[Warning] Failed to purge leftover test sessions in setUpClass: {e}")

    @classmethod
    def tearDownClass(cls):
        """Safety cleanup: delete any residual test sessions created by this test runner."""
        config.INTERNAL_SERVICE_SECRET = cls._prev_secret
        try:
            sessions_collection.delete_many({"id": {"$regex": r"^__test_session_"}})
        except Exception as e:
            print(f"[Warning] Failed to clean up residual test sessions in tearDownClass: {e}")

    def setUp(self):
        """Prepare unique test session identifiers and sample payloads for each test."""
        self.unique_id = uuid.uuid4().hex[:12]
        self.test_session_id = f"__test_session_{self.unique_id}__"
        self.test_title = f"Test Kyoto Journey {self.unique_id}"
        self.test_created_at = datetime.now(timezone.utc).isoformat()
        self.test_updated_at = self.test_created_at

        self.test_payload = {
            "id": self.test_session_id,
            "title": self.test_title,
            "messages": [
                {
                    "role": "user",
                    "content": "Plan a 5-day trip to Kyoto with cultural focus"
                },
                {
                    "role": "assistant",
                    "content": "Here is an amazing 5-day cultural itinerary for Kyoto!"
                }
            ],
            "activeTripId": "6ac29496e138b34f828a1102",
            "createdAt": self.test_created_at,
            "updatedAt": self.test_updated_at,
        }

    def tearDown(self):
        """Ensure test session is deleted from MongoDB Atlas even if test assertions fail."""
        try:
            if hasattr(self, 'test_session_id'):
                sessions_collection.delete_one({"id": self.test_session_id})
            if hasattr(self, 'extra_session_id'):
                sessions_collection.delete_one({"id": self.extra_session_id})
        except Exception as e:
            print(f"[Warning] Failed to clean up test session in tearDown: {e}")

    def test_create_session(self):
        """
        Verify POST /api/sessions creates a new session document:
        1. Returns HTTP 200 with saved session data.
        2. Direct MongoDB Atlas query confirms document exists in 'sessions' collection.
        3. All fields (id, title, messages, activeTripId, createdAt, updatedAt) are preserved.
        """
        response = self.client.post("/api/sessions", json=self.test_payload, headers=self.auth_headers)
        self.assertEqual(response.status_code, 200, f"Expected 200, got {response.status_code}: {response.text}")
        data = response.json()

        self.assertEqual(data.get("id"), self.test_session_id)
        self.assertEqual(data.get("title"), self.test_title)
        self.assertEqual(len(data.get("messages", [])), 2)
        self.assertEqual(data.get("activeTripId"), "6ac29496e138b34f828a1102")
        self.assertEqual(data.get("createdAt"), self.test_created_at)
        self.assertEqual(data.get("updatedAt"), self.test_updated_at)

        # Direct DB verification in MongoDB Atlas
        doc = sessions_collection.find_one({"id": self.test_session_id}, {"_id": 0})
        self.assertIsNotNone(doc, f"Session {self.test_session_id} not found in Atlas sessions_collection")
        self.assertEqual(doc.get("title"), self.test_title)
        self.assertEqual(len(doc.get("messages", [])), 2)
        self.assertEqual(doc.get("activeTripId"), "6ac29496e138b34f828a1102")

    def test_update_session_upsert(self):
        """
        Verify POST /api/sessions upserts an existing session:
        1. Create initial session.
        2. Post updated session with appended messages and modified activeTripId.
        3. Returns HTTP 200 with updated fields.
        4. Direct MongoDB query confirms updated fields and no duplicate documents created.
        """
        # 1. Initial creation
        create_res = self.client.post("/api/sessions", json=self.test_payload, headers=self.auth_headers)
        self.assertEqual(create_res.status_code, 200)

        # 2. Update session with new message and changed activeTripId
        updated_payload = dict(self.test_payload)
        updated_payload["title"] = f"{self.test_title} - Revised"
        updated_payload["messages"] = list(self.test_payload["messages"]) + [
            {"role": "user", "content": "Add Arashiyama bamboo grove to Day 2"}
        ]
        updated_payload["activeTripId"] = "7bc39597f249c450939b2213"
        updated_payload["updatedAt"] = datetime.now(timezone.utc).isoformat()

        update_res = self.client.post("/api/sessions", json=updated_payload, headers=self.auth_headers)
        self.assertEqual(update_res.status_code, 200)
        updated_data = update_res.json()

        self.assertEqual(updated_data.get("title"), updated_payload["title"])
        self.assertEqual(len(updated_data.get("messages", [])), 3)
        self.assertEqual(updated_data.get("activeTripId"), "7bc39597f249c450939b2213")

        # 3. Direct DB verification: single document updated in place
        docs = list(sessions_collection.find({"id": self.test_session_id}, {"_id": 0}))
        self.assertEqual(len(docs), 1, "Duplicate session documents created instead of upsert")
        self.assertEqual(docs[0].get("title"), updated_payload["title"])
        self.assertEqual(len(docs[0].get("messages", [])), 3)
        self.assertEqual(docs[0].get("activeTripId"), "7bc39597f249c450939b2213")

    def test_list_sessions(self):
        """
        Verify GET /api/sessions:
        1. Returns HTTP 200 with list of session objects.
        2. Newly created session is present in the returned list.
        """
        # Ensure session exists in database
        self.client.post("/api/sessions", json=self.test_payload, headers=self.auth_headers)

        response = self.client.get("/api/sessions", headers=self.auth_headers)
        self.assertEqual(response.status_code, 200)
        sessions_list = response.json()
        self.assertIsInstance(sessions_list, list)

        # Verify our session is present
        matching = [s for s in sessions_list if s.get("id") == self.test_session_id]
        self.assertEqual(len(matching), 1, f"Test session {self.test_session_id} not in GET /api/sessions list")
        self.assertEqual(matching[0].get("title"), self.test_title)

    def test_get_session_by_id(self):
        """
        Verify GET /api/sessions/{session_id}:
        1. Returns HTTP 200 with the exact session document.
        2. Preserves conversation messages and active trip reference.
        """
        # Ensure session exists
        self.client.post("/api/sessions", json=self.test_payload, headers=self.auth_headers)

        response = self.client.get(f"/api/sessions/{self.test_session_id}", headers=self.auth_headers)
        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertEqual(data.get("id"), self.test_session_id)
        self.assertEqual(data.get("title"), self.test_title)
        self.assertEqual(len(data.get("messages", [])), 2)
        self.assertEqual(data.get("activeTripId"), "6ac29496e138b34f828a1102")

    def test_get_session_not_found(self):
        """
        Verify GET /api/sessions/{non_existent} returns HTTP 404 with detail 'Session not found'.
        """
        non_existent_id = f"__test_non_existent_{uuid.uuid4().hex}__"
        response = self.client.get(f"/api/sessions/{non_existent_id}", headers=self.auth_headers)
        self.assertEqual(response.status_code, 404)
        data = response.json()
        self.assertEqual(data.get("detail"), "Session not found")

    def test_delete_session(self):
        """
        Verify DELETE /api/sessions/{session_id}:
        1. Returns HTTP 200 with status 'ok' and deleted_id.
        2. Subsequent GET /api/sessions/{session_id} returns HTTP 404.
        3. Direct MongoDB query confirms document is deleted from Atlas collection.
        """
        # Ensure session exists
        self.client.post("/api/sessions", json=self.test_payload, headers=self.auth_headers)

        # Execute DELETE
        response = self.client.delete(f"/api/sessions/{self.test_session_id}", headers=self.auth_headers)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data.get("status"), "ok")
        self.assertEqual(data.get("deleted_id"), self.test_session_id)
        self.assertIn("deleted successfully", data.get("message", "").lower())

        # Subsequent GET returns 404
        get_res = self.client.get(f"/api/sessions/{self.test_session_id}", headers=self.auth_headers)
        self.assertEqual(get_res.status_code, 404)
        self.assertEqual(get_res.json().get("detail"), "Session not found")

        # Direct DB query confirms deletion
        doc = sessions_collection.find_one({"id": self.test_session_id})
        self.assertIsNone(doc, f"Session {self.test_session_id} still exists in MongoDB Atlas")

    def test_delete_session_not_found(self):
        """
        Verify DELETE /api/sessions/{non_existent} returns HTTP 404 with detail 'Session not found'.
        """
        non_existent_id = f"__test_non_existent_{uuid.uuid4().hex}__"
        response = self.client.delete(f"/api/sessions/{non_existent_id}", headers=self.auth_headers)
        self.assertEqual(response.status_code, 404)
        data = response.json()
        self.assertEqual(data.get("detail"), "Session not found")

    def test_delete_session_repeat(self):
        """
        Verify idempotency / lifecycle safety of repeated DELETE:
        1. First DELETE returns 200.
        2. Second DELETE on same session ID returns 404 ('Session not found').
        """
        # Create session
        self.client.post("/api/sessions", json=self.test_payload, headers=self.auth_headers)

        # First DELETE
        del_1 = self.client.delete(f"/api/sessions/{self.test_session_id}", headers=self.auth_headers)
        self.assertEqual(del_1.status_code, 200)

        # Second DELETE
        del_2 = self.client.delete(f"/api/sessions/{self.test_session_id}", headers=self.auth_headers)
        self.assertEqual(del_2.status_code, 404)
        self.assertEqual(del_2.json().get("detail"), "Session not found")

    def test_list_sessions_sorted_by_updated_at(self):
        """
        Verify GET /api/sessions returns sessions sorted by updatedAt descending.
        """
        # Create first session with earlier updatedAt
        self.extra_session_id = f"__test_session_older_{uuid.uuid4().hex[:8]}__"
        older_payload = {
            "id": self.extra_session_id,
            "title": "Older Session",
            "messages": [],
            "createdAt": "2026-11-01T10:00:00Z",
            "updatedAt": "2026-11-01T10:00:00Z",
        }
        self.client.post("/api/sessions", json=older_payload, headers=self.auth_headers)

        # Create second session with newer updatedAt
        newer_payload = dict(self.test_payload)
        newer_payload["updatedAt"] = "2026-11-05T12:00:00Z"
        self.client.post("/api/sessions", json=newer_payload, headers=self.auth_headers)

        response = self.client.get("/api/sessions", headers=self.auth_headers)
        self.assertEqual(response.status_code, 200)
        data = response.json()

        # Find indexes of both test sessions in returned list
        indices = {s["id"]: idx for idx, s in enumerate(data) if s.get("id") in (self.test_session_id, self.extra_session_id)}
        self.assertIn(self.test_session_id, indices)
        self.assertIn(self.extra_session_id, indices)
        # Newer updatedAt should appear before older updatedAt
        self.assertLess(
            indices[self.test_session_id],
            indices[self.extra_session_id],
            "Sessions are not sorted by updatedAt descending"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
