"""
Phase 2 Authentication & Strict Multi-User Isolation Tests:
- Register, login, scrypt password hashing, refresh token rotation & reuse detection, logout, /api/auth/me
- Fail-closed 401 when unauthenticated, JWT_SECRET missing, token expired, invalid signature, wrong type, bad sub
- Strict per-user 403/404 isolation across trips, sessions, chat, and geocode routes
- Anti-spoofing isolation across ai_agent.py tools (outer_trip, generate_itinerary, get_itinerary, update_itinerary)
"""

from datetime import datetime, timedelta, timezone
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from bson import ObjectId
from fastapi.testclient import TestClient
import jwt
from pymongo.errors import DuplicateKeyError

import ai_agent
import config
from backend.auth import AuthContext, create_access_token, hash_password, verify_password
from backend.main import app


TEST_JWT_SECRET = "traventure-unit-test-jwt-secret-32-bytes-min"


class InMemoryCollection:
    def __init__(self, docs=None, unique_fields=()):
        self.docs = [dict(d) for d in (docs or [])]
        self.unique_fields = tuple(unique_fields)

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
            elif isinstance(v, dict):
                if "$regex" in v:
                    import re

                    flags = re.IGNORECASE if "i" in v.get("$options", "") else 0
                    if not re.search(v["$regex"], str(doc.get(k) or ""), flags):
                        return False
                else:
                    if doc.get(k) != v:
                        return False
            else:
                if doc.get(k) != v:
                    return False
        return True

    def find(self, query=None, projection=None):
        matched = [dict(d) for d in self.docs if self._matches(d, query or {})]

        class _Cursor(list):
            def sort(self_cursor, key, direction=1):
                return sorted(self_cursor, key=lambda x: x.get(key) or "", reverse=(direction < 0))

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
        for uf in self.unique_fields:
            if any(existing.get(uf) == d.get(uf) for existing in self.docs):
                raise DuplicateKeyError(f"Duplicate key on {uf}")
        self.docs.append(d)
        return MagicMock(inserted_id=d["_id"])

    def update_one(self, query, update, upsert=False, **kwargs):
        for idx, d in enumerate(self.docs):
            if self._matches(d, query):
                for k, v in (update.get("$set") or {}).items():
                    d[k] = v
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


class TestAuthAndStrictIsolation(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.user_a = str(ObjectId())
        self.user_b = str(ObjectId())
        self.trip_a_id = ObjectId()
        self.trip_b_id = ObjectId()

        self.fake_users = InMemoryCollection(unique_fields=("email",))
        self.fake_refresh = InMemoryCollection(unique_fields=("tokenHash",))
        self.fake_trips = InMemoryCollection([
            {
                "_id": self.trip_a_id,
                "user_id": self.user_a,
                "title": "User A Jaipur",
                "destination": "Jaipur",
                "duration": 2,
                "status": "completed",
                "tripPlan": [{"dayNumber": 1, "dayType": "Day 1", "activities": [{"place": "Hawa Mahal"}], "stops": []}],
            },
            {
                "_id": self.trip_b_id,
                "user_id": self.user_b,
                "title": "User B Secret Trip",
                "destination": "Goa",
                "duration": 3,
                "status": "published",
                "tripPlan": [{"dayNumber": 1, "dayType": "Day 1", "activities": [{"place": "Baga Beach"}], "stops": []}],
            },
        ])
        self.fake_sessions = InMemoryCollection(unique_fields=("id",))

    def _bearer(self, user_id, email="a@example.com", secret=TEST_JWT_SECRET, exp_sec=900, token_type="access"):
        token = jwt.encode(
            {
                "sub": user_id,
                "id": user_id,
                "email": email,
                "type": token_type,
                "exp": datetime.now(timezone.utc) + timedelta(seconds=exp_sec),
            },
            secret,
            algorithm="HS256",
        )
        return {"Authorization": f"Bearer {token}"}

    def test_scrypt_password_hashing_and_verification(self):
        hashed = hash_password("S3cur3Pass!")
        self.assertTrue(hashed.startswith("scrypt$"))
        self.assertTrue(verify_password("S3cur3Pass!", hashed))
        self.assertFalse(verify_password("WrongPass!", hashed))
        self.assertFalse(verify_password("S3cur3Pass!", "not-a-valid-hash"))

    def test_register_login_refresh_rotation_reuse_detection_and_logout(self):
        with (
            patch.object(config, "JWT_SECRET", TEST_JWT_SECRET),
            patch("backend.routers.auth.users_collection", self.fake_users),
            patch("backend.routers.auth.refresh_tokens_collection", self.fake_refresh),
        ):
            # 1. Register
            reg = self.client.post(
                "/api/auth/register",
                json={"email": "Traveler@Example.com ", "password": "Password123!", "name": "Asha"},
            )
            self.assertEqual(reg.status_code, 201)
            reg_body = reg.json()
            self.assertTrue(reg_body["accessToken"])
            self.assertEqual(reg_body["user"]["email"], "traveler@example.com")
            self.assertEqual(reg_body["user"]["name"], "Asha")
            first_refresh = reg.cookies.get(config.AUTH_COOKIE_NAME)
            self.assertTrue(first_refresh)

            # Duplicate email -> 409
            dup = self.client.post(
                "/api/auth/register",
                json={"email": "traveler@example.com", "password": "Password123!"},
            )
            self.assertEqual(dup.status_code, 409)

            # /api/auth/me works with issued access token
            me_res = self.client.get(
                "/api/auth/me",
                headers={"Authorization": f"Bearer {reg_body['accessToken']}"},
            )
            self.assertEqual(me_res.status_code, 200)
            self.assertEqual(me_res.json()["id"], reg_body["user"]["id"])

            # 2. Bad login -> 401; Valid login -> 200
            bad_login = self.client.post(
                "/api/auth/login",
                json={"email": "traveler@example.com", "password": "wrong"},
            )
            self.assertEqual(bad_login.status_code, 401)

            login_res = self.client.post(
                "/api/auth/login",
                json={"email": "traveler@example.com", "password": "Password123!"},
            )
            self.assertEqual(login_res.status_code, 200)
            login_refresh = login_res.cookies.get(config.AUTH_COOKIE_NAME)
            self.assertTrue(login_refresh)

            # 3. Refresh rotates token
            self.client.cookies.set(config.AUTH_COOKIE_NAME, login_refresh)
            ref_res = self.client.post("/api/auth/refresh")
            self.assertEqual(ref_res.status_code, 200)
            rotated_refresh = ref_res.cookies.get(config.AUTH_COOKIE_NAME)
            self.assertTrue(rotated_refresh)
            self.assertNotEqual(rotated_refresh, login_refresh)

            # 4. Reusing old rotated refresh token triggers revocation & 401
            self.client.cookies.set(config.AUTH_COOKIE_NAME, login_refresh)
            reuse_res = self.client.post("/api/auth/refresh")
            self.assertEqual(reuse_res.status_code, 401)

            # Subsequent attempt with the rotated token also fails (all active tokens revoked)
            self.client.cookies.set(config.AUTH_COOKIE_NAME, rotated_refresh)
            after_reuse = self.client.post("/api/auth/refresh")
            self.assertEqual(after_reuse.status_code, 401)

            # 5. Fresh login + logout revokes token
            login2 = self.client.post(
                "/api/auth/login",
                json={"email": "traveler@example.com", "password": "Password123!"},
            )
            self.assertEqual(login2.status_code, 200)
            logout_res = self.client.post("/api/auth/logout")
            self.assertEqual(logout_res.status_code, 200)
            self.assertEqual(self.client.post("/api/auth/refresh").status_code, 401)

    def test_unauthenticated_and_invalid_tokens_fail_closed_401(self):
        oid = str(self.trip_a_id)
        protected = [
            ("GET", "/api/auth/me", None),
            ("GET", "/api/trips", None),
            ("GET", f"/api/trips/{oid}", None),
            ("PATCH", f"/api/trips/{oid}/plan", {"tripPlan": []}),
            ("DELETE", f"/api/trips/{oid}", None),
            ("GET", "/api/sessions", None),
            ("GET", "/api/sessions/s1", None),
            ("POST", "/api/sessions", {"id": "s1", "title": "T", "messages": []}),
            ("DELETE", "/api/sessions/s1", None),
            ("POST", "/api/chat", {"messages": [{"role": "user", "content": "hi"}]}),
            ("GET", "/api/geocode?place=Jaipur", None),
            ("POST", "/api/geocode/batch", {"places": ["Hawa Mahal"], "destination": "Jaipur"}),
        ]
        self.client.cookies.clear()
        for method, path, body in protected:
            with self.subTest(method=method, path=path):
                res = self.client.request(method, path, json=body)
                self.assertEqual(res.status_code, 401)

        with patch.object(config, "JWT_SECRET", ""):
            self.assertEqual(
                self.client.get("/api/trips", headers=self._bearer(self.user_a)).status_code,
                401,
            )

        with patch.object(config, "JWT_SECRET", TEST_JWT_SECRET):
            self.assertEqual(
                self.client.get("/api/trips", headers=self._bearer(self.user_a, exp_sec=-10)).status_code,
                401,
            )
            self.assertEqual(
                self.client.get("/api/trips", headers=self._bearer(self.user_a, secret="wrong-secret-key-at-least-32-bytes")).status_code,
                401,
            )
            self.assertEqual(
                self.client.get("/api/trips", headers=self._bearer(self.user_a, token_type="refresh")).status_code,
                401,
            )
            self.assertEqual(
                self.client.get("/api/trips", headers=self._bearer("default")).status_code,
                401,
            )

    def test_cross_user_isolation_across_trips_sessions_chat_and_geocode(self):
        with (
            patch.object(config, "JWT_SECRET", TEST_JWT_SECRET),
            patch("backend.routers.trips.trips_collection", self.fake_trips),
            patch("backend.routers.trips.sessions_collection", self.fake_sessions),
            patch("backend.routers.sessions.sessions_collection", self.fake_sessions),
            patch("backend.routers.chat.trips_collection", self.fake_trips),
            patch("backend.routers.geocode.trips_collection", self.fake_trips),
        ):
            headers_a = self._bearer(self.user_a, "a@example.com")
            headers_b = self._bearer(self.user_b, "b@example.com")

            # Trips list only shows own trips (even if User B's trip has status='published')
            list_a = self.client.get("/api/trips", headers=headers_a)
            self.assertEqual(list_a.status_code, 200)
            self.assertEqual([t["_id"] for t in list_a.json()], [str(self.trip_a_id)])

            # Cross-user trip GET / PATCH / DELETE / chat / geocode -> 403
            b_tid = str(self.trip_b_id)
            self.assertEqual(self.client.get(f"/api/trips/{b_tid}", headers=headers_a).status_code, 403)
            self.assertEqual(
                self.client.patch(f"/api/trips/{b_tid}/plan", json={"tripPlan": []}, headers=headers_a).status_code,
                403,
            )
            self.assertEqual(self.client.delete(f"/api/trips/{b_tid}", headers=headers_a).status_code, 403)
            self.assertEqual(
                self.client.post(
                    "/api/chat",
                    json={"messages": [{"role": "user", "content": "hi"}], "trip_id": b_tid},
                    headers=headers_a,
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.post(
                    "/api/geocode/batch",
                    json={"places": ["Baga Beach"], "destination": "Goa", "trip_id": b_tid},
                    headers=headers_a,
                ).status_code,
                403,
            )

            # Session isolation + spoofed userId ignored + cross-user 403/404
            s_post = self.client.post(
                "/api/sessions",
                json={"id": "sess-1", "userId": self.user_b, "title": "A Session", "messages": []},
                headers=headers_a,
            )
            self.assertEqual(s_post.status_code, 200)
            self.assertEqual(s_post.json()["userId"], self.user_a)

            self.assertEqual(self.client.get("/api/sessions", headers=headers_b).json(), [])
            self.assertEqual(self.client.get("/api/sessions/sess-1", headers=headers_b).status_code, 403)
            self.assertEqual(self.client.get("/api/sessions/nonexistent", headers=headers_b).status_code, 404)
            self.assertEqual(
                self.client.post(
                    "/api/sessions",
                    json={"id": "sess-1", "title": "Overwrite", "messages": []},
                    headers=headers_b,
                ).status_code,
                403,
            )
            self.assertEqual(self.client.delete("/api/sessions/sess-1", headers=headers_b).status_code, 403)
            self.assertEqual(self.client.delete("/api/sessions/nonexistent", headers=headers_b).status_code, 404)

    def test_agent_tools_enforce_user_isolation_and_block_userid_spoofing(self):
        with patch.object(ai_agent, "trips_collection", self.fake_trips):
            # Missing auth fails closed
            tok_none = ai_agent.set_active_auth_context(None)
            try:
                self.assertIn("Authentication required", ai_agent.outer_trip({"destination": "Jaipur", "duration": 2}))
                self.assertIn("Authentication required", ai_agent.get_itinerary({}))
                upd_err = ai_agent.update_itinerary({
                    "trip_id": str(self.trip_a_id),
                    "operation": "update_field",
                    "field_name": "title",
                    "field_value": "X",
                })
                self.assertEqual(upd_err["status"], "error")
            finally:
                ai_agent.reset_active_auth_context(tok_none)

            # User A authenticated: spoofing user_id in tool arguments has zero effect
            tok_a = ai_agent.set_active_auth_context(AuthContext(user_id=self.user_a, email="a@example.com"))
            trip_tok = ai_agent.set_active_turn_trip_id(None)
            try:
                # 1. get_itinerary ignores spoofed user_id / $where and returns only User A's trip
                res_spoof_list = ai_agent.get_itinerary({"user_id": self.user_b, "$where": "1==1"})
                self.assertIn("User A Jaipur", res_spoof_list)
                self.assertNotIn("User B Secret Trip", res_spoof_list)

                # 2. get_itinerary with User B's trip_id returns no trips
                res_other_tid = ai_agent.get_itinerary({"trip_id": str(self.trip_b_id)})
                self.assertIn("No trips found", res_other_tid)

                # 3. outer_trip ignores spoofed user_id and binds inserted doc to auth.user_id
                with patch.object(ai_agent, "generate_itinerary", return_value="generated") as mock_gen:
                    out = ai_agent.outer_trip({
                        "destination": "Udaipur",
                        "duration": 2,
                        "user_id": self.user_b,
                    })
                self.assertEqual(out, "generated")
                mock_gen.assert_called_once()
                newest = self.fake_trips.docs[-1]
                self.assertEqual(newest["user_id"], self.user_a)

                # 4. outer_trip retry on User B's trip_id denied
                retry_other = ai_agent.outer_trip({"trip_id": str(self.trip_b_id), "destination": "Goa", "duration": 2})
                self.assertIn("Permission denied", retry_other)

                # 5. update_itinerary on User B's trip_id denied; update_field on user_id denied
                upd_other = ai_agent.update_itinerary({
                    "trip_id": str(self.trip_b_id),
                    "operation": "update_field",
                    "field_name": "title",
                    "field_value": "Hijacked",
                })
                self.assertEqual(upd_other["status"], "error")
                self.assertIn("Permission denied", upd_other["message"])

                upd_uid = ai_agent.update_itinerary({
                    "trip_id": str(self.trip_a_id),
                    "operation": "update_field",
                    "field_name": "user_id",
                    "field_value": self.user_b,
                })
                self.assertEqual(upd_uid["status"], "error")
            finally:
                ai_agent.reset_active_turn_trip_id(trip_tok)
                ai_agent.reset_active_auth_context(tok_a)


if __name__ == "__main__":
    unittest.main(verbosity=2)
