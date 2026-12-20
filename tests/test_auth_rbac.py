"""
Unit and API tests for Phase 3 Authentication & RBAC Scoping:
- Fail-closed 401 on unauthenticated requests, empty/invalid secrets, bad JWTs, invalid roles/ObjectIds
- Valid HS256 PyJWT and X-Internal-Secret authentication
- Cross-user draft isolation (403 on GET/PATCH/DELETE/chat/geocode/tool spoofing)
- Published trip read-only chat vs mutation denial for 'user'
- User-scoped session isolation and cross-user session overwrite prevention (403)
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
from backend.auth import AuthContext, can_delete_trip, can_read_trip, can_write_trip
from backend.main import app


TEST_JWT_SECRET = "unit-test-jwt-secret-key-32-bytes"
TEST_INTERNAL_SECRET = "unit-test-internal-secret-key"


class InMemoryCollection:
    def __init__(self, docs=None):
        self.docs = [dict(d) for d in (docs or [])]

    def _matches(self, doc, query):
        if not query:
            return True
        for k, v in query.items():
            if k == "$or":
                if not any(self._matches(doc, sub) for sub in v):
                    return False
            elif k == "$and":
                if not all(self._matches(doc, sub) for sub in v):
                    return False
            else:
                if doc.get(k) != v:
                    return False
        return True

    def find(self, query=None, projection=None):
        matched = [dict(d) for d in self.docs if self._matches(d, query or {})]

        class _Cursor(list):
            def sort(self_cursor, key, direction=1):
                self_cursor.sort_val = sorted(
                    self_cursor,
                    key=lambda x: x.get(key) or "",
                    reverse=(direction < 0),
                )
                return self_cursor.sort_val

        return _Cursor(matched)

    def find_one(self, query=None, projection=None):
        for d in self.docs:
            if self._matches(d, query or {}):
                copy = dict(d)
                if projection and projection.get("_id") == 0:
                    copy.pop("_id", None)
                return copy
        return None

    def insert_one(self, doc):
        d = dict(doc)
        d.setdefault("_id", ObjectId())
        self.docs.append(d)
        return MagicMock(inserted_id=d["_id"])

    def update_one(self, query, update, upsert=False, **kwargs):
        for idx, d in enumerate(self.docs):
            if self._matches(d, query):
                for k, v in (update.get("$set") or {}).items():
                    d[k] = v
                for k, v in (update.get("$inc") or {}).items():
                    d[k] = d.get(k, 0) + v
                self.docs[idx] = d
                return MagicMock(matched_count=1, modified_count=1)
        if upsert:
            new_doc = dict(query)
            new_doc.update(update.get("$set") or {})
            self.docs.append(new_doc)
            return MagicMock(matched_count=0, modified_count=0)
        return MagicMock(matched_count=0, modified_count=0)

    def update_many(self, query, update):
        count = 0
        for d in self.docs:
            if self._matches(d, query):
                for k, v in (update.get("$set") or {}).items():
                    d[k] = v
                count += 1
        return MagicMock(matched_count=count, modified_count=count)

    def delete_one(self, query):
        for idx, d in enumerate(self.docs):
            if self._matches(d, query):
                self.docs.pop(idx)
                return MagicMock(deleted_count=1)
        return MagicMock(deleted_count=0)


class TestAuthAndRBAC(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.user_a = str(ObjectId())
        self.user_b = str(ObjectId())
        self.manager_a = str(ObjectId())
        self.admin_id = str(ObjectId())
        self.superadmin_id = str(ObjectId())

        self.draft_a_id = ObjectId()
        self.published_a_id = ObjectId()
        self.draft_b_id = ObjectId()

        self.fake_itineraries = InMemoryCollection([
            {
                "_id": self.draft_a_id,
                "createdBy": ObjectId(self.user_a),
                "title": "User A Draft",
                "destination": "Jaipur",
                "duration": "2 Days",
                "budget": 1000,
                "status": "draft",
                "isActive": True,
                "dailyPlan": [{"day": 1, "title": "Day 1", "activities": []}],
                "stops": [],
                "__v": 0,
            },
            {
                "_id": self.published_a_id,
                "createdBy": ObjectId(self.manager_a),
                "title": "Published Public Trip",
                "destination": "Goa",
                "duration": "3 Days",
                "budget": 2000,
                "status": "published",
                "isActive": True,
                "dailyPlan": [{"day": 1, "title": "Day 1", "activities": []}],
                "stops": [],
                "__v": 0,
            },
            {
                "_id": self.draft_b_id,
                "createdBy": ObjectId(self.user_b),
                "title": "User B Private Draft",
                "destination": "Manali",
                "duration": "2 Days",
                "budget": 1500,
                "status": "draft",
                "isActive": True,
                "dailyPlan": [{"day": 1, "title": "Day 1", "activities": []}],
                "stops": [],
                "__v": 0,
            },
        ])
        self.fake_sessions = InMemoryCollection()

    def _internal_headers(self, user_id, role="user"):
        return {
            "X-Internal-Secret": TEST_INTERNAL_SECRET,
            "X-User-Id": user_id,
            "X-User-Role": role,
        }

    def _jwt_headers(self, user_id, role="user", secret=TEST_JWT_SECRET, exp_delta_sec=3600):
        payload = {
            "id": user_id,
            "role": role,
            "email": "traveler@example.com",
            "exp": datetime.now(timezone.utc) + timedelta(seconds=exp_delta_sec),
        }
        token = jwt.encode(payload, secret, algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    def test_unauthenticated_requests_return_401(self):
        oid = str(self.draft_a_id)
        endpoints = [
            ("GET", "/api/trips", None),
            ("GET", f"/api/trips/{oid}", None),
            ("PATCH", f"/api/trips/{oid}/plan", {"dailyPlan": []}),
            ("DELETE", f"/api/trips/{oid}", None),
            ("GET", "/api/sessions", None),
            ("GET", "/api/sessions/s1", None),
            ("POST", "/api/sessions", {"id": "s1", "title": "T", "messages": []}),
            ("DELETE", "/api/sessions/s1", None),
            ("POST", "/api/chat", {"messages": [{"role": "user", "content": "hi"}]}),
            ("GET", "/api/geocode?place=Jaipur", None),
            ("POST", "/api/geocode/batch", {"places": ["Hawa Mahal"], "destination": "Jaipur"}),
        ]
        for method, path, body in endpoints:
            with self.subTest(method=method, path=path):
                res = self.client.request(method, path, json=body)
                self.assertEqual(res.status_code, 401)

    def test_fail_closed_internal_secret_and_jwt_validation(self):
        # Empty server secret must reject even empty X-Internal-Secret header
        with patch.object(config, "INTERNAL_SERVICE_SECRET", ""):
            res = self.client.get(
                "/api/trips",
                headers={"X-Internal-Secret": "", "X-User-Id": self.user_a, "X-User-Role": "user"},
            )
            self.assertEqual(res.status_code, 401)

        with patch.object(config, "INTERNAL_SERVICE_SECRET", TEST_INTERNAL_SECRET):
            # Wrong secret
            res_wrong = self.client.get(
                "/api/trips",
                headers={"X-Internal-Secret": "wrong", "X-User-Id": self.user_a, "X-User-Role": "user"},
            )
            self.assertEqual(res_wrong.status_code, 401)

            # Invalid ObjectId
            res_bad_oid = self.client.get(
                "/api/trips",
                headers={"X-Internal-Secret": TEST_INTERNAL_SECRET, "X-User-Id": "default", "X-User-Role": "user"},
            )
            self.assertEqual(res_bad_oid.status_code, 401)

            # Invalid role
            res_bad_role = self.client.get(
                "/api/trips",
                headers={"X-Internal-Secret": TEST_INTERNAL_SECRET, "X-User-Id": self.user_a, "X-User-Role": "superuser"},
            )
            self.assertEqual(res_bad_role.status_code, 401)

        # JWT checks
        with patch.object(config, "JWT_SECRET", ""):
            res_no_secret = self.client.get("/api/trips", headers=self._jwt_headers(self.user_a))
            self.assertEqual(res_no_secret.status_code, 401)

        with patch.object(config, "JWT_SECRET", TEST_JWT_SECRET):
            # Expired token
            res_exp = self.client.get("/api/trips", headers=self._jwt_headers(self.user_a, exp_delta_sec=-60))
            self.assertEqual(res_exp.status_code, 401)

            # Bad signature
            res_bad_sig = self.client.get("/api/trips", headers=self._jwt_headers(self.user_a, secret="other-secret"))
            self.assertEqual(res_bad_sig.status_code, 401)

    def test_valid_jwt_and_internal_secret_and_cross_user_isolation(self):
        with (
            patch.object(config, "JWT_SECRET", TEST_JWT_SECRET),
            patch.object(config, "INTERNAL_SERVICE_SECRET", TEST_INTERNAL_SECRET),
            patch("backend.routers.trips.itineraries_collection", self.fake_itineraries),
            patch("backend.routers.trips.sessions_collection", self.fake_sessions),
            patch("backend.routers.chat.itineraries_collection", self.fake_itineraries),
            patch("backend.routers.geocode.itineraries_collection", self.fake_itineraries),
        ):
            # User A with JWT sees own draft + published trip, NOT User B's draft
            list_res = self.client.get("/api/trips", headers=self._jwt_headers(self.user_a))
            self.assertEqual(list_res.status_code, 200)
            returned_ids = {t["_id"] for t in list_res.json()}
            self.assertIn(str(self.draft_a_id), returned_ids)
            self.assertIn(str(self.published_a_id), returned_ids)
            self.assertNotIn(str(self.draft_b_id), returned_ids)

            # User A cannot read, edit, delete, chat, or geocode-write User B's draft -> 403
            b_id = str(self.draft_b_id)
            headers_a = self._internal_headers(self.user_a, "user")
            self.assertEqual(self.client.get(f"/api/trips/{b_id}", headers=headers_a).status_code, 403)
            self.assertEqual(
                self.client.patch(f"/api/trips/{b_id}/plan", json={"dailyPlan": []}, headers=headers_a).status_code,
                403,
            )
            self.assertEqual(self.client.delete(f"/api/trips/{b_id}", headers=headers_a).status_code, 403)
            self.assertEqual(
                self.client.post(
                    "/api/chat",
                    json={"messages": [{"role": "user", "content": "hi"}], "trip_id": b_id},
                    headers=headers_a,
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.post(
                    "/api/geocode/batch",
                    json={"places": ["Manali"], "destination": "Manali", "trip_id": b_id},
                    headers=headers_a,
                ).status_code,
                403,
            )

            # User A CAN read-only chat on active published trip, CANNOT mutate it via PATCH/DELETE
            pub_id = str(self.published_a_id)
            with patch("backend.routers.chat.agentic_task", return_value={"role": "assistant", "text": "Goa info"}):
                chat_pub = self.client.post(
                    "/api/chat",
                    json={"messages": [{"role": "user", "content": "What is the weather?"}], "trip_id": pub_id},
                    headers=headers_a,
                )
            self.assertEqual(chat_pub.status_code, 200)
            self.assertEqual(
                self.client.patch(f"/api/trips/{pub_id}/plan", json={"dailyPlan": []}, headers=headers_a).status_code,
                403,
            )
            self.assertEqual(self.client.delete(f"/api/trips/{pub_id}", headers=headers_a).status_code, 403)

            # User A CAN edit and delete their own draft
            patch_a = self.client.patch(
                f"/api/trips/{self.draft_a_id}/plan",
                json={"dailyPlan": [{"day": 1, "title": "Updated", "activities": []}]},
                headers=headers_a,
            )
            self.assertEqual(patch_a.status_code, 200)
            del_a = self.client.delete(f"/api/trips/{self.draft_a_id}", headers=headers_a)
            self.assertEqual(del_a.status_code, 200)

    def test_agent_tools_enforce_auth_and_prevent_trip_id_spoofing(self):
        with patch.object(ai_agent, "itineraries_collection", self.fake_itineraries):
            # Fail closed when AuthContext is missing
            token_none = ai_agent.set_active_auth_context(None)
            try:
                self.assertIn("Authentication required", ai_agent.outer_trip({"destination": "Goa", "duration": 2}))
                self.assertIn("Authentication required", ai_agent.get_itinerary({}))
                err_upd = ai_agent.update_itinerary({
                    "trip_id": str(self.draft_a_id),
                    "operation": "update_field",
                    "field_name": "title",
                    "field_value": "X",
                })
                self.assertEqual(err_upd["status"], "error")
            finally:
                ai_agent.reset_active_auth_context(token_none)

            # User A cannot spoof trip_id of User B's draft or published trip in outer_trip / update_itinerary
            token_a = ai_agent.set_active_auth_context(AuthContext(user_id=self.user_a, role="user"))
            trip_tok = ai_agent._active_turn_trip_id.set(None)
            try:
                spoof_outer = ai_agent.outer_trip({"trip_id": str(self.draft_b_id), "destination": "Manali", "duration": 2})
                self.assertIn("Permission denied", spoof_outer)

                spoof_upd = ai_agent.update_itinerary({
                    "trip_id": str(self.draft_b_id),
                    "operation": "update_field",
                    "field_name": "title",
                    "field_value": "Hijacked",
                })
                self.assertEqual(spoof_upd["status"], "error")
                self.assertIn("Permission denied", spoof_upd["message"])

                # Read-only on published trip in get_itinerary works; update_itinerary denied
                pub_read = ai_agent.get_itinerary({"trip_id": str(self.published_a_id)})
                self.assertIn("Published Public Trip", pub_read)
                pub_mut = ai_agent.update_itinerary({
                    "trip_id": str(self.published_a_id),
                    "operation": "update_field",
                    "field_name": "title",
                    "field_value": "Hijacked",
                })
                self.assertEqual(pub_mut["status"], "error")
                self.assertIn("Permission denied", pub_mut["message"])

                # Cannot read User B's private draft via get_itinerary
                priv_read = ai_agent.get_itinerary({"trip_id": str(self.draft_b_id)})
                self.assertIn("No trips found", priv_read)
            finally:
                ai_agent._active_turn_trip_id.reset(trip_tok)
                ai_agent.reset_active_auth_context(token_a)

    def test_session_userid_isolation_and_overwrite_prevention(self):
        with (
            patch.object(config, "INTERNAL_SERVICE_SECRET", TEST_INTERNAL_SECRET),
            patch("backend.routers.sessions.sessions_collection", self.fake_sessions),
        ):
            headers_a = self._internal_headers(self.user_a, "user")
            headers_b = self._internal_headers(self.user_b, "user")

            # User A creates session s1 (even if client tries to spoof userId in payload, server overwrites)
            res_a = self.client.post(
                "/api/sessions",
                json={"id": "sess-shared-id", "userId": self.user_b, "title": "User A Session", "messages": []},
                headers=headers_a,
            )
            self.assertEqual(res_a.status_code, 200)
            self.assertEqual(res_a.json()["userId"], self.user_a)

            # User B cannot see, fetch, overwrite, or delete User A's session
            list_b = self.client.get("/api/sessions", headers=headers_b)
            self.assertEqual(list_b.status_code, 200)
            self.assertEqual(list_b.json(), [])

            self.assertEqual(self.client.get("/api/sessions/sess-shared-id", headers=headers_b).status_code, 404)
            self.assertEqual(self.client.delete("/api/sessions/sess-shared-id", headers=headers_b).status_code, 404)
            overwrite_b = self.client.post(
                "/api/sessions",
                json={"id": "sess-shared-id", "title": "Hijacked", "messages": []},
                headers=headers_b,
            )
            self.assertEqual(overwrite_b.status_code, 403)

            # Unowned legacy session (userId: None) must also return 403 instead of DuplicateKeyError
            self.fake_sessions.insert_one({"id": "sess-legacy-unowned", "userId": None, "title": "Legacy", "messages": []})
            legacy_res = self.client.post(
                "/api/sessions",
                json={"id": "sess-legacy-unowned", "title": "Takeover", "messages": []},
                headers=headers_a,
            )
            self.assertEqual(legacy_res.status_code, 403)

    def test_rbac_policy_matrix_helpers(self):
        draft_owned_by_user = {"createdBy": ObjectId(self.user_a), "status": "draft", "isActive": True}
        published_owned_by_user = {"createdBy": ObjectId(self.user_a), "status": "published", "isActive": True}
        published_owned_by_mgr = {"createdBy": ObjectId(self.manager_a), "status": "published", "isActive": True}

        user_auth = AuthContext(user_id=self.user_a, role="user")
        mgr_auth = AuthContext(user_id=self.manager_a, role="trip-manager")
        admin_auth = AuthContext(user_id=self.admin_id, role="admin")
        super_auth = AuthContext(user_id=self.superadmin_id, role="superadmin")

        self.assertTrue(can_write_trip(draft_owned_by_user, user_auth))
        self.assertTrue(can_delete_trip(draft_owned_by_user, user_auth))
        self.assertFalse(can_write_trip(published_owned_by_user, user_auth))
        self.assertFalse(can_delete_trip(published_owned_by_user, user_auth))

        self.assertTrue(can_read_trip(published_owned_by_mgr, user_auth))
        self.assertTrue(can_write_trip(published_owned_by_mgr, mgr_auth))
        self.assertFalse(can_delete_trip(published_owned_by_mgr, mgr_auth))
        self.assertFalse(can_delete_trip(published_owned_by_mgr, admin_auth))
        self.assertTrue(can_delete_trip(published_owned_by_mgr, super_auth))


if __name__ == "__main__":
    unittest.main(verbosity=2)
