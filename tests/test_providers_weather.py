"""
Unit tests for GET /api/providers/weather:
- 401 fail-closed auth checks (missing header, invalid token, expired token, wrong type, unset JWT_SECRET)
- 422 query validation checks (missing destination, out-of-range days)
- 400 validation checks (whitespace-only destination, provider empty-string error)
- 200 authenticated response shape, optional fields, destination trimming, and days propagation
- 404 unknown location and 502 upstream/network/unexpected errors
"""

from datetime import datetime, timedelta, timezone
import os
import sys
import unittest
from unittest.mock import patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from bson import ObjectId
from fastapi.testclient import TestClient
import jwt

import config
from backend.main import app


TEST_JWT_SECRET = "traventure-unit-test-jwt-secret-32-bytes-min"


def _sample_weather_payload(days: int = 5):
    return {
        "location": {
            "name": "Jaipur",
            "latitude": 26.91962,
            "longitude": 75.78781,
            "country": "India",
            "admin1": "Rajasthan",
            "timezone": "Asia/Kolkata",
        },
        "current": {
            "temperature_c": 28.5,
            "humidity_pct": 42,
            "weather_code": 0,
            "condition": "Clear sky",
        },
        "daily": [
            {
                "date": f"2026-12-{25 + i:02d}",
                "condition": "Clear sky",
                "temp_max_c": 29.1,
                "temp_min_c": 14.2,
                "precipitation_prob_pct": 0,
            }
            for i in range(days)
        ],
        "provider": "open-meteo",
    }


class TestProvidersWeather(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.client.cookies.clear()
        self.user_id = str(ObjectId())

    def _bearer(self, user_id=None, secret=TEST_JWT_SECRET, exp_sec=900, token_type="access"):
        uid = user_id or self.user_id
        token = jwt.encode(
            {
                "sub": uid,
                "id": uid,
                "email": "traveler@example.com",
                "type": token_type,
                "exp": datetime.now(timezone.utc) + timedelta(seconds=exp_sec),
            },
            secret,
            algorithm="HS256",
        )
        return {"Authorization": f"Bearer {token}"}

    def test_auth_401_rejects_unauthenticated_invalid_expired_and_missing_secret(self):
        with patch("backend.routers.providers.get_weather_data") as mock_weather:
            # Unauthenticated
            res = self.client.get("/api/providers/weather?destination=Jaipur")
            self.assertEqual(res.status_code, 401)

            # Unset JWT_SECRET
            with patch.object(config, "JWT_SECRET", ""):
                res = self.client.get("/api/providers/weather?destination=Jaipur", headers=self._bearer())
                self.assertEqual(res.status_code, 401)

            with patch.object(config, "JWT_SECRET", TEST_JWT_SECRET):
                # Invalid signature
                bad_headers = self._bearer(secret="wrong-secret-key-at-least-32-bytes")
                self.assertEqual(
                    self.client.get("/api/providers/weather?destination=Jaipur", headers=bad_headers).status_code,
                    401,
                )

                # Expired token
                exp_headers = self._bearer(exp_sec=-10)
                self.assertEqual(
                    self.client.get("/api/providers/weather?destination=Jaipur", headers=exp_headers).status_code,
                    401,
                )

                # Wrong token type
                refresh_headers = self._bearer(token_type="refresh")
                self.assertEqual(
                    self.client.get("/api/providers/weather?destination=Jaipur", headers=refresh_headers).status_code,
                    401,
                )

            mock_weather.assert_not_called()

    def test_validation_422_and_400(self):
        with (
            patch.object(config, "JWT_SECRET", TEST_JWT_SECRET),
            patch("backend.routers.providers.get_weather_data") as mock_weather,
        ):
            headers = self._bearer()

            # Missing destination -> 422
            self.assertEqual(self.client.get("/api/providers/weather", headers=headers).status_code, 422)

            # Out-of-range days -> 422
            self.assertEqual(
                self.client.get("/api/providers/weather?destination=Jaipur&days=0", headers=headers).status_code,
                422,
            )
            self.assertEqual(
                self.client.get("/api/providers/weather?destination=Jaipur&days=17", headers=headers).status_code,
                422,
            )

            # Whitespace-only destination -> 400
            res_ws = self.client.get("/api/providers/weather?destination=%20%20%20", headers=headers)
            self.assertEqual(res_ws.status_code, 400)
            mock_weather.assert_not_called()

            # Provider empty-string error -> 400
            mock_weather.return_value = {"error": "Destination name must be a non-empty string"}
            res_err = self.client.get("/api/providers/weather?destination=Jaipur", headers=headers)
            self.assertEqual(res_err.status_code, 400)

    def test_authenticated_200_shape_and_days_propagation(self):
        with (
            patch.object(config, "JWT_SECRET", TEST_JWT_SECRET),
            patch("backend.routers.providers.get_weather_data") as mock_weather,
        ):
            headers = self._bearer()
            expected = _sample_weather_payload(days=3)
            mock_weather.return_value = expected

            res = self.client.get("/api/providers/weather?destination=%20Jaipur%20&days=3", headers=headers)
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json(), expected)
            mock_weather.assert_called_once_with("Jaipur", days=3)

            # Default days=5 and nullable fields allowed
            mock_weather.reset_mock()
            nullable_payload = {
                "location": {"name": None, "latitude": 26.9, "longitude": 75.7},
                "current": {"condition": "Clear sky"},
                "daily": [{"date": "2026-12-25", "condition": "Clear sky", "precipitation_prob_pct": None}],
                "provider": "openweathermap",
            }
            mock_weather.return_value = nullable_payload
            res_default = self.client.get("/api/providers/weather?destination=Jaipur", headers=headers)
            self.assertEqual(res_default.status_code, 200)
            body = res_default.json()
            self.assertIsNone(body["location"]["name"])
            self.assertIsNone(body["daily"][0]["precipitation_prob_pct"])
            self.assertEqual(body["provider"], "openweathermap")
            mock_weather.assert_called_once_with("Jaipur", days=5)

    def test_unknown_location_404_and_upstream_errors_502(self):
        with (
            patch.object(config, "JWT_SECRET", TEST_JWT_SECRET),
            patch("backend.routers.providers.get_weather_data") as mock_weather,
        ):
            headers = self._bearer()

            # 404 unknown location
            mock_weather.return_value = {"error": "Could not find coordinates for destination 'Atlantis'"}
            res_404 = self.client.get("/api/providers/weather?destination=Atlantis", headers=headers)
            self.assertEqual(res_404.status_code, 404)

            # 502 upstream HTTP / network error string
            mock_weather.return_value = {"error": "Forecast service error (HTTP 503)"}
            res_502_http = self.client.get("/api/providers/weather?destination=Jaipur", headers=headers)
            self.assertEqual(res_502_http.status_code, 502)

            mock_weather.return_value = {"error": "Geocoding network request failed: timed out"}
            res_502_net = self.client.get("/api/providers/weather?destination=Jaipur", headers=headers)
            self.assertEqual(res_502_net.status_code, 502)

            # 502 non-dict payload
            mock_weather.return_value = None
            res_502_none = self.client.get("/api/providers/weather?destination=Jaipur", headers=headers)
            self.assertEqual(res_502_none.status_code, 502)

            # 502 unexpected exception
            mock_weather.side_effect = RuntimeError("unexpected failure")
            res_502_exc = self.client.get("/api/providers/weather?destination=Jaipur", headers=headers)
            self.assertEqual(res_502_exc.status_code, 502)


if __name__ == "__main__":
    unittest.main(verbosity=2)
