"""
Unit and API tests for Phase 5 synchronous JSON POST /api/chat contract:
- Synchronous ChatResponse (role, content, active_trip_id) via JWT and X-Internal-Secret
- AuthContext scoping and 403/404 handling for trip_id
- aiGenerationStatus='failed' marking on unhandled agentic_task exception
- Complete ContextVar cleanup after both success and exception
"""

from datetime import datetime, timedelta, timezone
import os
import sys
import unittest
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
import jwt

import ai_agent
import config
from backend.main import app


TEST_JWT_SECRET = "unit-test-chat-sync-jwt-secret-32b"
TEST_INTERNAL_SECRET = "unit-test-chat-sync-internal-secret"


class _InMemoryItineraries:
    def __init__(self, docs=None):
        self.docs = [dict(d) for d in (docs or [])]

    def find_one(self, query):
        for d in self.docs:
            if all(d.get(k) == v for k, v in query.items()):
                return dict(d)
        return None

    def update_one(self, query, update, **kwargs):
        for idx, d in enumerate(self.docs):
            if all(d.get(k) == v for k, v in query.items()):
                for k, v in (update.get("$set") or {}).items():
                    d[k] = v
                for k, v in (update.get("$inc") or {}).items():
                    d[k] = d.get(k, 0) + v
                self.docs[idx] = d
                return MagicMock(matched_count=1, modified_count=1)
        return MagicMock(matched_count=0, modified_count=0)


class TestChatSyncEndpoint(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, raise_server_exceptions=False)
        self.user_a = ObjectId()
        self.user_b = ObjectId()
        self.planning_trip_id = ObjectId()
        self.completed_trip_id = ObjectId()
        self.other_draft_id = ObjectId()

        self.fake_itineraries = _InMemoryItineraries([
            {
                "_id": self.planning_trip_id,
                "createdBy": self.user_a,
                "status": "draft",
                "aiGenerationStatus": "planning",
                "isActive": True,
                "__v": 0,
            },
            {
                "_id": self.completed_trip_id,
                "createdBy": self.user_a,
                "status": "draft",
                "aiGenerationStatus": "completed",
                "isActive": True,
                "__v": 1,
            },
            {
                "_id": self.other_draft_id,
                "createdBy": self.user_b,
                "status": "draft",
                "aiGenerationStatus": "planning",
                "isActive": True,
                "__v": 0,
            },
        ])

    def _internal_headers(self, user_oid, role="user"):
        return {
            "X-Internal-Secret": TEST_INTERNAL_SECRET,
            "X-User-Id": str(user_oid),
            "X-User-Role": role,
        }

    def _jwt_headers(self, user_oid, role="user"):
        token = jwt.encode(
            {
                "id": str(user_oid),
                "role": role,
                "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
            },
            TEST_JWT_SECRET,
            algorithm="HS256",
        )
        return {"Authorization": f"Bearer {token}"}

    def test_sync_chat_response_with_jwt_and_internal_secret(self):
        observed = {}

        def fake_agentic(messages_payload):
            auth_ctx = ai_agent.get_active_auth_context()
            observed["user_id"] = auth_ctx.user_id if auth_ctx else None
            observed["role"] = auth_ctx.role if auth_ctx else None
            observed["location"] = ai_agent._active_user_location.get()
            ai_agent.set_active_turn_trip_id(str(self.completed_trip_id))
            return {"role": "assistant", "text": "Here is your synchronous reply."}

        with (
            patch.object(config, "JWT_SECRET", TEST_JWT_SECRET),
            patch.object(config, "INTERNAL_SERVICE_SECRET", TEST_INTERNAL_SECRET),
            patch("backend.routers.chat.itineraries_collection", self.fake_itineraries),
            patch("backend.routers.chat.agentic_task", side_effect=fake_agentic),
        ):
            # 1. Via Bearer JWT
            res_jwt = self.client.post(
                "/api/chat",
                json={
                    "messages": [{"role": "user", "content": "Plan Jaipur"}],
                    "user_location": {"lat": 26.9124, "lng": 75.7873},
                },
                headers=self._jwt_headers(self.user_a, "user"),
            )
            self.assertEqual(res_jwt.status_code, 200)
            self.assertEqual(
                res_jwt.json(),
                {
                    "role": "assistant",
                    "content": "Here is your synchronous reply.",
                    "active_trip_id": str(self.completed_trip_id),
                },
            )
            self.assertEqual(observed["user_id"], str(self.user_a))
            self.assertEqual(observed["role"], "user")
            self.assertEqual(observed["location"], {"lat": 26.9124, "lng": 75.7873})
            self.assertIsNone(ai_agent.get_active_auth_context())
            self.assertIsNone(ai_agent._active_user_location.get())
            self.assertIsNone(ai_agent.get_active_turn_trip_id())

            # 2. Via X-Internal-Secret with trip_id
            res_int = self.client.post(
                "/api/chat",
                json={
                    "messages": [{"role": "user", "content": "Summarize trip"}],
                    "trip_id": str(self.completed_trip_id),
                },
                headers=self._internal_headers(self.user_a, "trip-manager"),
            )
            self.assertEqual(res_int.status_code, 200)
            self.assertEqual(observed["role"], "trip-manager")
            self.assertEqual(res_int.json()["active_trip_id"], str(self.completed_trip_id))
            self.assertIsNone(ai_agent.get_active_auth_context())
            self.assertIsNone(ai_agent.get_active_turn_trip_id())

    def test_chat_rejects_missing_or_cross_user_trip_id(self):
        with (
            patch.object(config, "INTERNAL_SERVICE_SECRET", TEST_INTERNAL_SECRET),
            patch("backend.routers.chat.itineraries_collection", self.fake_itineraries),
        ):
            headers = self._internal_headers(self.user_a, "user")

            res_missing = self.client.post(
                "/api/chat",
                json={"messages": [{"role": "user", "content": "hi"}], "trip_id": str(ObjectId())},
                headers=headers,
            )
            self.assertEqual(res_missing.status_code, 404)

            res_forbidden = self.client.post(
                "/api/chat",
                json={"messages": [{"role": "user", "content": "hi"}], "trip_id": str(self.other_draft_id)},
                headers=headers,
            )
            self.assertEqual(res_forbidden.status_code, 403)

    def test_unhandled_agent_exception_marks_planning_trip_failed_and_resets_contextvars(self):
        def crashing_agentic(messages_payload):
            ai_agent.set_active_turn_trip_id(str(self.planning_trip_id))
            raise RuntimeError("Simulated LLM outage")

        with (
            patch.object(config, "INTERNAL_SERVICE_SECRET", TEST_INTERNAL_SECRET),
            patch("backend.routers.chat.itineraries_collection", self.fake_itineraries),
            patch("backend.routers.chat.agentic_task", side_effect=crashing_agentic),
        ):
            res = self.client.post(
                "/api/chat",
                json={
                    "messages": [{"role": "user", "content": "Plan a 3-day trip"}],
                    "user_location": {"lat": 26.9, "lng": 75.8},
                },
                headers=self._internal_headers(self.user_a, "user"),
            )
            self.assertEqual(res.status_code, 500)
            updated = self.fake_itineraries.find_one({"_id": self.planning_trip_id})
            self.assertEqual(updated["aiGenerationStatus"], "failed")
            self.assertEqual(updated["__v"], 1)

            # ContextVars must be cleanly reset even after unhandled crash
            self.assertIsNone(ai_agent.get_active_auth_context())
            self.assertIsNone(ai_agent._active_user_location.get())
            self.assertIsNone(ai_agent.get_active_turn_trip_id())

        # Completed trips must NOT be downgraded to 'failed' if a later turn errors
        def crashing_on_completed(messages_payload):
            ai_agent.set_active_turn_trip_id(str(self.completed_trip_id))
            raise RuntimeError("Simulated edit failure")

        with (
            patch.object(config, "INTERNAL_SERVICE_SECRET", TEST_INTERNAL_SECRET),
            patch("backend.routers.chat.itineraries_collection", self.fake_itineraries),
            patch("backend.routers.chat.agentic_task", side_effect=crashing_on_completed),
        ):
            res2 = self.client.post(
                "/api/chat",
                json={"messages": [{"role": "user", "content": "Edit"}], "trip_id": str(self.completed_trip_id)},
                headers=self._internal_headers(self.user_a, "user"),
            )
            self.assertEqual(res2.status_code, 500)
            completed_doc = self.fake_itineraries.find_one({"_id": self.completed_trip_id})
            self.assertEqual(completed_doc["aiGenerationStatus"], "completed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
