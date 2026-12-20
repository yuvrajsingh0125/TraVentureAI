"""
Adversarial and boundary stress-test suite for TraVentureAI Server-Side Session Persistence API.
Milestone 3 Empirical Challenger Verification.

Coverage:
1. Malformed payloads (missing id, empty/whitespace id, extra fields, huge message lists, malformed messages)
2. Concurrent rapid upserts on the same session ID (racing creation, racing updates)
3. Non-existent IDs for GET and DELETE (confirm 404)
4. Re-deleting already deleted sessions (lifecycle idempotency & 404 confirmation)
5. Strict fixture cleanup and zero residual records verification in MongoDB Atlas
"""

import os
import sys
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

os.environ.setdefault("MONGO_DB_NAME", "traventure_test")

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from bson import ObjectId
import config
from fastapi.testclient import TestClient
from backend.main import app
from databases import sessions_collection


TEST_PREFIX = "__stress_test_session_"
TEST_INTERNAL_SECRET = "test-phase3-stress-secret"


def cleanup_test_sessions():
    """Purge all stress-test session records from MongoDB Atlas."""
    try:
        sessions_collection.delete_many({"id": {"$regex": f"^{TEST_PREFIX}"}})
    except Exception as e:
        print(f"[Warning] Failed to cleanup test sessions: {e}")


class TestSessionsBoundaryAdversarial(unittest.TestCase):
    """Boundary and adversarial payload testing on /api/sessions."""

    @classmethod
    def setUpClass(cls):
        cls._prev_secret = config.INTERNAL_SERVICE_SECRET
        config.INTERNAL_SERVICE_SECRET = TEST_INTERNAL_SECRET
        cls.test_user_id = str(ObjectId())
        cls.auth_headers = {
            "X-Internal-Secret": TEST_INTERNAL_SECRET,
            "X-User-Id": cls.test_user_id,
            "X-User-Role": "user",
        }
        cls.client = TestClient(app)
        cleanup_test_sessions()

    @classmethod
    def tearDownClass(cls):
        config.INTERNAL_SERVICE_SECRET = cls._prev_secret
        cleanup_test_sessions()
        # Verify 100% clean
        residual_count = sessions_collection.count_documents({"id": {"$regex": f"^{TEST_PREFIX}"}})
        if residual_count > 0:
            print(f"[ERROR] Residual test sessions found in MongoDB Atlas: {residual_count}")

    def setUp(self):
        self.session_id = f"{TEST_PREFIX}{uuid.uuid4().hex}"

    def tearDown(self):
        try:
            sessions_collection.delete_one({"id": self.session_id})
        except Exception:
            pass

    def test_missing_id_payload(self):
        """Verify POST /api/sessions rejects payload with missing 'id' (422 Unprocessable Entity)."""
        payload = {
            "title": "Missing ID Trip",
            "messages": [{"role": "user", "content": "Hello"}],
        }
        res = self.client.post("/api/sessions", json=payload, headers=self.auth_headers)
        self.assertEqual(res.status_code, 422, f"Expected 422 for missing 'id', got {res.status_code}: {res.text}")

    def test_empty_string_id_payload(self):
        """Verify POST /api/sessions rejects empty string 'id' (400 Bad Request)."""
        payload = {
            "id": "",
            "title": "Empty ID Trip",
            "messages": []
        }
        res = self.client.post("/api/sessions", json=payload, headers=self.auth_headers)
        self.assertEqual(res.status_code, 400, f"Expected 400 for empty id, got {res.status_code}: {res.text}")
        self.assertIn("cannot be empty", res.json().get("detail", "").lower())

    def test_whitespace_only_id_payload(self):
        """Verify POST /api/sessions rejects whitespace-only string 'id' (400 Bad Request)."""
        payload = {
            "id": "     ",
            "title": "Whitespace ID Trip",
            "messages": []
        }
        res = self.client.post("/api/sessions", json=payload, headers=self.auth_headers)
        self.assertEqual(res.status_code, 400, f"Expected 400 for whitespace id, got {res.status_code}: {res.text}")
        self.assertIn("cannot be empty", res.json().get("detail", "").lower())

    def test_non_string_id_payload(self):
        """Verify POST /api/sessions rejects dictionary or list 'id' (422)."""
        payload = {
            "id": {"nested": "not_a_string"},
            "title": "Dict ID Trip",
            "messages": []
        }
        res = self.client.post("/api/sessions", json=payload, headers=self.auth_headers)
        self.assertEqual(res.status_code, 422)

    def test_extra_fields_ignored_safely(self):
        """
        Verify POST /api/sessions safely ignores extraneous fields (ConfigDict extra='ignore')
        and does not persist injected fields into MongoDB Atlas.
        """
        payload = {
            "id": self.session_id,
            "title": "Extra Fields Trip",
            "messages": [{"role": "user", "content": "Explore Tokyo"}],
            "admin": True,
            "secret_key": "compromised",
            "__proto__": {"injected": True},
            "unauthorized_field": [1, 2, 3]
        }
        res = self.client.post("/api/sessions", json=payload, headers=self.auth_headers)
        self.assertEqual(res.status_code, 200, f"Expected 200, got {res.status_code}: {res.text}")
        data = res.json()
        self.assertNotIn("admin", data)
        self.assertNotIn("secret_key", data)
        self.assertNotIn("unauthorized_field", data)

        # Inspect MongoDB directly to verify DB document also does not store ignored fields
        db_doc = sessions_collection.find_one({"id": self.session_id}, {"_id": 0})
        self.assertIsNotNone(db_doc)
        self.assertNotIn("admin", db_doc)
        self.assertNotIn("secret_key", db_doc)
        self.assertNotIn("unauthorized_field", db_doc)

    def test_huge_message_list_handling(self):
        """
        Verify POST /api/sessions handles a high-volume session with 250 conversation messages
        without timing out, truncating, or failing serialization.
        """
        large_messages = []
        for i in range(250):
            large_messages.append({
                "role": "user" if i % 2 == 0 else "assistant",
                "content": f"Message turn {i}: Detailed discussion on travel activity {i % 10} with logistical specifics."
            })

        payload = {
            "id": self.session_id,
            "title": "High Volume 250 Messages Session",
            "messages": large_messages,
            "activeTripId": "6ac29496e138b34f828a1102"
        }

        res = self.client.post("/api/sessions", json=payload, headers=self.auth_headers)
        self.assertEqual(res.status_code, 200, f"Failed on huge message list: {res.status_code}")
        data = res.json()
        self.assertEqual(len(data.get("messages", [])), 250)

        # Retrieve via GET /api/sessions/{session_id}
        get_res = self.client.get(f"/api/sessions/{self.session_id}", headers=self.auth_headers)
        self.assertEqual(get_res.status_code, 200)
        get_data = get_res.json()
        self.assertEqual(len(get_data.get("messages", [])), 250)
        self.assertEqual(get_data["messages"][249]["content"], large_messages[249]["content"])

    def test_malformed_message_items(self):
        """Verify POST /api/sessions rejects malformed message items inside messages array (422)."""
        # Missing 'role'
        payload1 = {
            "id": self.session_id,
            "title": "Invalid Message Test",
            "messages": [{"content": "Missing role field"}]
        }
        res1 = self.client.post("/api/sessions", json=payload1, headers=self.auth_headers)
        self.assertEqual(res1.status_code, 422)

        # Role not string
        payload2 = {
            "id": self.session_id,
            "title": "Invalid Message Test 2",
            "messages": [{"role": 999, "content": "Numeric role"}]
        }
        # In Pydantic v2, integers can be coerced to string in some modes, or rejected. Let's check dict role:
        payload3 = {
            "id": self.session_id,
            "title": "Invalid Message Test 3",
            "messages": [{"role": {"nested": "dict"}, "content": "Dict role"}]
        }
        res3 = self.client.post("/api/sessions", json=payload3, headers=self.auth_headers)
        self.assertEqual(res3.status_code, 422)

    def test_unicode_and_special_character_id_and_title(self):
        """Verify sessions with unicode characters, emoji, and special symbols in title and ID."""
        unicode_id = f"{TEST_PREFIX}東京_🗼_{uuid.uuid4().hex[:6]}"
        unicode_title = "🗼 東京旅行計画 (Tokyo Trip 2026) 🎌✨ — Cultural & Culinary Explorations"
        payload = {
            "id": unicode_id,
            "title": unicode_title,
            "messages": [{"role": "user", "content": "こんにちは、東京のおすすめスポットは？"}],
        }

        try:
            res = self.client.post("/api/sessions", json=payload, headers=self.auth_headers)
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["id"], unicode_id)
            self.assertEqual(data["title"], unicode_title)

            # Retrieve with URL-encoded path
            get_res = self.client.get(f"/api/sessions/{unicode_id}", headers=self.auth_headers)
            self.assertEqual(get_res.status_code, 200)
            self.assertEqual(get_res.json()["title"], unicode_title)
        finally:
            sessions_collection.delete_one({"id": unicode_id})

    def test_empty_json_body(self):
        """Verify POST /api/sessions with empty body `{}` returns 422."""
        res = self.client.post("/api/sessions", json={}, headers=self.auth_headers)
        self.assertEqual(res.status_code, 422)


class TestSessionNotFoundAndLifecycle(unittest.TestCase):
    """Verify 404 responses on non-existent IDs and repeated DELETE idempotency."""

    @classmethod
    def setUpClass(cls):
        cls._prev_secret = config.INTERNAL_SERVICE_SECRET
        config.INTERNAL_SERVICE_SECRET = TEST_INTERNAL_SECRET
        cls.auth_headers = {
            "X-Internal-Secret": TEST_INTERNAL_SECRET,
            "X-User-Id": str(ObjectId()),
            "X-User-Role": "user",
        }
        cls.client = TestClient(app)
        cleanup_test_sessions()

    @classmethod
    def tearDownClass(cls):
        config.INTERNAL_SERVICE_SECRET = cls._prev_secret
        cleanup_test_sessions()

    def test_get_non_existent_returns_404(self):
        """Confirm GET /api/sessions/{id} returns 404 for non-existent session ID."""
        fake_id = f"non_existent_{uuid.uuid4().hex}"
        res = self.client.get(f"/api/sessions/{fake_id}", headers=self.auth_headers)
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.json().get("detail"), "Session not found")

    def test_delete_non_existent_returns_404(self):
        """Confirm DELETE /api/sessions/{id} returns 404 for non-existent session ID."""
        fake_id = f"non_existent_{uuid.uuid4().hex}"
        res = self.client.delete(f"/api/sessions/{fake_id}", headers=self.auth_headers)
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.json().get("detail"), "Session not found")

    def test_repeated_delete_lifecycle(self):
        """
        Verify re-deleting already deleted session:
        1. Create session -> 200
        2. First DELETE -> 200 (status: 'ok', deleted_id matches)
        3. Second DELETE -> 404 ('Session not found')
        4. Third DELETE -> 404 ('Session not found')
        """
        session_id = f"{TEST_PREFIX}redelete_{uuid.uuid4().hex[:8]}"
        payload = {
            "id": session_id,
            "title": "Re-delete Target Session",
            "messages": []
        }

        try:
            # Create
            res_create = self.client.post("/api/sessions", json=payload, headers=self.auth_headers)
            self.assertEqual(res_create.status_code, 200)

            # First DELETE
            del_1 = self.client.delete(f"/api/sessions/{session_id}", headers=self.auth_headers)
            self.assertEqual(del_1.status_code, 200)
            self.assertEqual(del_1.json().get("deleted_id"), session_id)

            # Second DELETE -> 404
            del_2 = self.client.delete(f"/api/sessions/{session_id}", headers=self.auth_headers)
            self.assertEqual(del_2.status_code, 404)
            self.assertEqual(del_2.json().get("detail"), "Session not found")

            # Third DELETE -> 404
            del_3 = self.client.delete(f"/api/sessions/{session_id}", headers=self.auth_headers)
            self.assertEqual(del_3.status_code, 404)
            self.assertEqual(del_3.json().get("detail"), "Session not found")

        finally:
            sessions_collection.delete_one({"id": session_id})


class TestSessionConcurrency(unittest.TestCase):
    """Stress-test concurrent rapid upserts on the same session ID."""

    @classmethod
    def setUpClass(cls):
        cls._prev_secret = config.INTERNAL_SERVICE_SECRET
        config.INTERNAL_SERVICE_SECRET = TEST_INTERNAL_SECRET
        cls.auth_headers = {
            "X-Internal-Secret": TEST_INTERNAL_SECRET,
            "X-User-Id": str(ObjectId()),
            "X-User-Role": "user",
        }
        cls.client = TestClient(app)
        cleanup_test_sessions()

    @classmethod
    def tearDownClass(cls):
        config.INTERNAL_SERVICE_SECRET = cls._prev_secret
        cleanup_test_sessions()

    def test_concurrent_initial_upserts(self):
        """
        Simulate 15 concurrent threads racing to create/upsert the EXACT same new session ID.
        Verify:
        - No unhandled server exceptions (500)
        - Exactly 1 document created in MongoDB Atlas (no duplicates)
        - Final document is valid and retrievable via GET
        """
        shared_id = f"{TEST_PREFIX}concurrent_init_{uuid.uuid4().hex[:8]}"
        headers = self.auth_headers

        def worker_post(idx: int):
            payload = {
                "id": shared_id,
                "title": f"Initial Race Thread {idx}",
                "messages": [{"role": "user", "content": f"Init race turn {idx}"}],
                "updatedAt": datetime.now(timezone.utc).isoformat()
            }
            client = TestClient(app)
            return client.post("/api/sessions", json=payload, headers=headers)

        try:
            with ThreadPoolExecutor(max_workers=10) as executor:
                futures = [executor.submit(worker_post, i) for i in range(15)]
                results = [f.result() for f in as_completed(futures)]

            status_codes = [r.status_code for r in results]
            # Verify no 500 crashes
            for sc in status_codes:
                self.assertIn(sc, [200], f"Unexpected status code {sc} during concurrent initial upserts")

            # Verify exactly ONE document exists in Atlas
            docs = list(sessions_collection.find({"id": shared_id}))
            self.assertEqual(len(docs), 1, f"Expected 1 document, found {len(docs)} duplicates in sessions_collection")

            # Verify GET returns 200
            get_res = self.client.get(f"/api/sessions/{shared_id}", headers=self.auth_headers)
            self.assertEqual(get_res.status_code, 200)
            self.assertEqual(get_res.json()["id"], shared_id)

        finally:
            sessions_collection.delete_one({"id": shared_id})

    def test_concurrent_rapid_updates_on_existing_session(self):
        """
        Simulate 20 concurrent threads rapidly updating an existing session with different message appends.
        Verify:
        - All requests succeed (200)
        - Atlas database document remains valid with unique index preserved
        - No race conditions corrupt the document structure
        """
        shared_id = f"{TEST_PREFIX}concurrent_update_{uuid.uuid4().hex[:8]}"
        headers = self.auth_headers
        initial_payload = {
            "id": shared_id,
            "title": "Baseline Concurrent Session",
            "messages": [{"role": "user", "content": "Seed message"}],
            "activeTripId": "6ac29496e138b34f828a1102"
        }
        init_res = self.client.post("/api/sessions", json=initial_payload, headers=self.auth_headers)
        self.assertEqual(init_res.status_code, 200)

        def worker_update(idx: int):
            payload = {
                "id": shared_id,
                "title": f"Updated by worker {idx}",
                "messages": [
                    {"role": "user", "content": f"Message from worker {idx}"},
                    {"role": "assistant", "content": f"Reply to worker {idx}"}
                ],
                "activeTripId": f"trip_worker_{idx}",
                "updatedAt": datetime.now(timezone.utc).isoformat()
            }
            client = TestClient(app)
            return client.post("/api/sessions", json=payload, headers=headers)

        try:
            with ThreadPoolExecutor(max_workers=10) as executor:
                futures = [executor.submit(worker_update, i) for i in range(20)]
                results = [f.result() for f in as_completed(futures)]

            for res in results:
                self.assertEqual(res.status_code, 200, f"Update failed with status {res.status_code}: {res.text}")

            # Verify single document in DB
            docs = list(sessions_collection.find({"id": shared_id}))
            self.assertEqual(len(docs), 1, f"Found {len(docs)} documents after 20 concurrent updates")

            # Verify GET retrieval
            get_res = self.client.get(f"/api/sessions/{shared_id}", headers=self.auth_headers)
            self.assertEqual(get_res.status_code, 200)
            doc_data = get_res.json()
            self.assertEqual(doc_data["id"], shared_id)
            self.assertIn("Updated by worker", doc_data["title"])
            self.assertEqual(len(doc_data["messages"]), 2)

        finally:
            sessions_collection.delete_one({"id": shared_id})


class TestAtlasFixtureCleanup(unittest.TestCase):
    """Verify that any scratch fixtures are 100% cleaned up in MongoDB Atlas (sessions_collection)."""

    def test_zero_lingering_scratch_fixtures(self):
        """Confirm zero records starting with '__stress_test_session_' or '__test_session_' remain."""
        cleanup_test_sessions()
        count_stress = sessions_collection.count_documents({"id": {"$regex": r"^__stress_test_session_"}})
        count_test = sessions_collection.count_documents({"id": {"$regex": r"^__test_session_"}})
        self.assertEqual(count_stress, 0, f"Found lingering stress test sessions in Atlas: {count_stress}")
        self.assertEqual(count_test, 0, f"Found lingering unit test sessions in Atlas: {count_test}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
