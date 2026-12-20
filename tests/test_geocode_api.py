"""
Automated API tests for Geocoding and Mapping Service in TraVentureAI.
Milestone 4: R4 Interactive Map Canvas & Coordinate Resolution.

Execution Runtime: Python 3.14 (in .linuxenv/bin/python)
Framework: Python standard library unittest + fastapi.testclient.TestClient
"""

import os
import sys
import unittest
from unittest.mock import patch

os.environ.setdefault("MONGO_DB_NAME", "traventure_test")

# Ensure repository root is on sys.path
cur = os.path.abspath(os.path.dirname(__file__))
while cur and cur != os.path.dirname(cur):
    if os.path.exists(os.path.join(cur, "backend")):
        if cur not in sys.path:
            sys.path.insert(0, cur)
        break
    cur = os.path.dirname(cur)

from bson import ObjectId
import config
from fastapi.testclient import TestClient
from backend.main import app
from backend.routers.geocode import _GEOCODE_CACHE, resolve_place_coordinates, resolve_destination_coordinates

TEST_INTERNAL_SECRET = "test-phase3-geocode-secret"


class TestGeocodeAPI(unittest.TestCase):
    """
    Test suite verifying coordinate resolution and batch geocoding for Interactive Map Canvas.
    """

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

    @classmethod
    def tearDownClass(cls):
        config.INTERNAL_SERVICE_SECRET = cls._prev_secret

    def test_01_geocode_single_place_success(self):
        """Verify geocoding a known landmark with destination context."""
        resp = self.client.get("/api/geocode", params={"place": "Golden Temple", "destination": "Amritsar"}, headers=self.auth_headers)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("lat", data)
        self.assertIn("lng", data)
        self.assertAlmostEqual(data["lat"], 31.62, delta=0.1)
        self.assertAlmostEqual(data["lng"], 74.87, delta=0.1)
        self.assertIn(data["source"], ["nominatim", "open-meteo", "destination_approx"])

    def test_02_geocode_single_unknown_with_destination_fallback(self):
        """Verify fallback to destination approximation when place name is obscure."""
        resp = self.client.get("/api/geocode", params={"place": "CompletelyFakeLandmarkXYZ999", "destination": "Amritsar"}, headers=self.auth_headers)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("lat", data)
        self.assertIn("lng", data)
        self.assertEqual(data["source"], "destination_approx")
        self.assertAlmostEqual(data["lat"], 31.62, delta=0.5)

    def test_03_geocode_single_not_found_without_destination(self):
        """Verify 404 is returned when place cannot be resolved and no destination is provided."""
        resp = self.client.get("/api/geocode", params={"place": "NonExistentPlaceZQX987321"}, headers=self.auth_headers)
        self.assertEqual(resp.status_code, 404)
        self.assertIn("detail", resp.json())

    def test_04_geocode_batch_resolution(self):
        """Verify batch endpoint geocodes multiple activities and provides destination coords."""
        payload = {
            "places": ["Golden Temple", "Jallianwala Bagh", "Partition Museum", "Local Chai Stall"],
            "destination": "Amritsar"
        }
        resp = self.client.post("/api/geocode/batch", json=payload, headers=self.auth_headers)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        self.assertIn("destination_coords", data)
        self.assertIsNotNone(data["destination_coords"])
        self.assertAlmostEqual(data["destination_coords"]["lat"], 31.62, delta=0.2)

        results = data["results"]
        self.assertIn("Golden Temple", results)
        self.assertIn("Jallianwala Bagh", results)
        self.assertIn("Local Chai Stall", results)

        # Every place must have valid coordinates
        for place, coords in results.items():
            self.assertIsNotNone(coords, f"Place '{place}' should have resolved coordinates")
            self.assertIsInstance(coords["lat"], float)
            self.assertIsInstance(coords["lng"], float)

    def test_05_cache_behavior(self):
        """Verify that cached queries return instantly from memory."""
        cache_key = "test_custom_marker::amritsar"
        _GEOCODE_CACHE[cache_key] = {
            "lat": 31.63,
            "lng": 74.88,
            "name": "Cached Test Place",
            "source": "nominatim"
        }

        resp = self.client.get("/api/geocode", params={"place": "test_custom_marker", "destination": "Amritsar"}, headers=self.auth_headers)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["lat"], 31.63)
        self.assertEqual(data["name"], "Cached Test Place")

    def test_06_destination_coordinates_resolution(self):
        """Verify resolving city coordinates for McLeod Ganj."""
        coords = resolve_destination_coordinates("McLeod Ganj")
        self.assertIsNotNone(coords)
        self.assertAlmostEqual(coords["lat"], 32.24, delta=0.2)
        self.assertAlmostEqual(coords["lng"], 76.32, delta=0.2)

    def test_07_rejects_out_of_region_homonyms(self):
        """Verify batch geocoding rejects cross-continent homonyms like Jaipur-in-Rome or Johari-in-Kenya."""
        payload = {
            "places": ["1135 AD Restaurant", "Johari Bazaar", "LMB (Lakshmi Mishthan Bhandar)", "Hawa Mahal"],
            "destination": "Jaipur"
        }
        resp = self.client.post("/api/geocode/batch", json=payload, headers=self.auth_headers)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        dest = data["destination_coords"]
        self.assertIsNotNone(dest)

        for place, coords in data["results"].items():
            self.assertIsNotNone(coords)
            # Every resolved pin must stay close to Jaipur (~26.91, 75.82), never Italy or Kenya
            self.assertAlmostEqual(coords["lat"], dest["lat"], delta=1.5, msg=f"{place} lat drifted out of Jaipur")
            self.assertAlmostEqual(coords["lng"], dest["lng"], delta=1.5, msg=f"{place} lng drifted out of Jaipur")


if __name__ == "__main__":
    unittest.main()

