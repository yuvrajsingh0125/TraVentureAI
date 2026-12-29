"""
Unit and integration tests for `get_place_details` and `get_current_location` tools
and chat geolocation plumbing in TraVentureAI.

Execution Runtime: Python 3.14 (in .linuxenv/bin/python)
Framework: Python standard library unittest
"""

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
from fastapi.testclient import TestClient
import config
from backend.auth import create_access_token
from backend.main import app
from providers.maps import fetch_place_details
from ai_agent import (
    registry,
    SYSTEM_PROMPT,
    get_place_details,
    get_current_location,
    set_active_user_location,
    reset_active_user_location,
    _active_user_location,
)


class TestMapsToolsRegistry(unittest.TestCase):
    """Verify new tools are registered with valid OpenAI schemas and documented in SYSTEM_PROMPT."""

    def test_tools_registered_and_in_prompt(self):
        for tool_name in ("get_place_details", "get_current_location"):
            self.assertIn(tool_name, registry)
            self.assertTrue(callable(registry[tool_name]["function"]))
            fn = registry[tool_name]["schema"]["function"]
            self.assertEqual(fn["name"], tool_name)
            self.assertIn(tool_name, SYSTEM_PROMPT)


class TestPlaceDetailsTool(unittest.TestCase):
    """Verify fetch_place_details and get_place_details formatting and edge cases."""

    def test_missing_args_returns_error(self):
        res = fetch_place_details()
        self.assertIn("error", res)
        text = get_place_details({})
        self.assertIn("Error", text)

    @patch("providers.maps.GOOGLE_MAPS_API_KEY", "test-fake-key")
    @patch("providers.maps.requests.get")
    def test_fetch_by_place_id_success(self, mock_get):
        mock_res = MagicMock()
        mock_res.status_code = 200
        mock_res.json.return_value = {
            "id": "ChIJ_hawa_mahal",
            "displayName": {"text": "Hawa Mahal"},
            "formattedAddress": "Hawa Mahal Rd, Badi Choupad, Jaipur",
            "rating": 4.6,
            "userRatingCount": 145000,
            "priceLevel": "PRICE_LEVEL_INEXPENSIVE",
            "internationalPhoneNumber": "+91 141 261 8862",
            "regularOpeningHours": {
                "openNow": True,
                "weekdayDescriptions": ["Monday: 9:00 AM – 5:00 PM"],
            },
            "editorialSummary": {"text": "Iconic 1799 sandstone palace with 953 jharokha windows."},
            "reviews": [
                {"authorAttribution": {"displayName": "Asha"}, "rating": 5, "text": {"text": "Stunning architecture."}}
            ],
            "googleMapsUri": "https://maps.google.com/?cid=123",
        }
        mock_get.return_value = mock_res

        formatted = get_place_details({"place_id": "ChIJ_hawa_mahal"})
        self.assertIn("Place Details for Hawa Mahal:", formatted)
        self.assertIn("Open now", formatted)
        self.assertIn("+91 141 261 8862", formatted)
        self.assertIn("Monday: 9:00 AM – 5:00 PM", formatted)
        self.assertIn("Stunning architecture.", formatted)

    @patch("providers.maps.GOOGLE_MAPS_API_KEY", "test-fake-key")
    @patch("providers.maps.search_places")
    @patch("providers.maps.requests.get")
    def test_fetch_by_query_lookup(self, mock_get, mock_search):
        mock_search.return_value = [{"id": "ChIJ_resolved", "name": "City Palace"}]
        mock_res = MagicMock()
        mock_res.status_code = 200
        mock_res.json.return_value = {
            "id": "ChIJ_resolved",
            "displayName": {"text": "City Palace"},
            "formattedAddress": "Tulsi Marg, Jaipur",
        }
        mock_get.return_value = mock_res

        details = fetch_place_details(query="City Palace, Jaipur")
        self.assertEqual(details["id"], "ChIJ_resolved")
        self.assertEqual(details["name"], "City Palace")
        mock_search.assert_called_once()


class TestCurrentLocationTool(unittest.TestCase):
    """Verify get_current_location ContextVar lookup and FastAPI /api/chat propagation."""

    def test_location_not_shared_message(self):
        token = set_active_user_location(None)
        try:
            text = get_current_location()
            self.assertIn("not currently shared", text)
        finally:
            reset_active_user_location(token)

    @patch("ai_agent.requests.get")
    def test_location_shared_returns_coords_and_address(self, mock_get):
        mock_res = MagicMock()
        mock_res.status_code = 200
        mock_res.json.return_value = {"display_name": "MI Road, Jaipur, Rajasthan, India"}
        mock_get.return_value = mock_res

        token = set_active_user_location({"lat": 26.9154, "lng": 75.8189, "accuracy": 25.4})
        try:
            text = get_current_location()
            self.assertIn("Latitude: 26.9154", text)
            self.assertIn("Longitude: 75.8189", text)
            self.assertIn("Accuracy: ~25 meters", text)
            self.assertIn("MI Road, Jaipur", text)
        finally:
            reset_active_user_location(token)

    def test_chat_endpoint_sets_and_resets_location_context(self):
        client = TestClient(app)
        observed = {}

        def fake_agentic(messages_payload):
            observed["location"] = _active_user_location.get()
            observed["last_user_content"] = messages_payload[-1]["content"]
            return {"role": "assistant", "text": "Mock nearby response"}

        with patch.object(config, "JWT_SECRET", "traventure-unit-test-jwt-secret-32-bytes-min"), patch(
            "backend.routers.chat.agentic_task", side_effect=fake_agentic
        ):
            token, _ = create_access_token(str(ObjectId()), "maps@example.com")
            res = client.post(
                "/api/chat",
                json={
                    "messages": [{"role": "user", "content": "Find cafes near me"}],
                    "user_location": {"lat": 26.912, "lng": 75.805, "accuracy": 18},
                },
                headers={"Authorization": f"Bearer {token}"},
            )

        self.assertEqual(res.status_code, 200)
        self.assertEqual(observed["location"]["lat"], 26.912)
        self.assertEqual(observed["location"]["lng"], 75.805)
        self.assertIn("[User Current Location: lat=26.912, lng=75.805]", observed["last_user_content"])
        # Confirm ContextVar was cleanly reset after request finished
        self.assertIsNone(_active_user_location.get())


if __name__ == "__main__":
    unittest.main(verbosity=2)
