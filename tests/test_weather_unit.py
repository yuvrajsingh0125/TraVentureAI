"""
Unit and integration tests for Open-Meteo Weather Provider and AI Agent Tool Registry.
Acceptance Criteria 1 (AC1): TraVentureAI Weather Feature.

Execution Runtime: Python 3.14.7 stdlib unittest
Target Location: tests/test_weather_unit.py
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch
import requests

# Ensure project root is available on sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from providers.weather import (
    WMO_WEATHER_CODES,
    fetch_forecast,
    geocode_location,
    get_weather_data,
    get_weather_forecast_text,
    normalize_weather_code,
)
from ai_agent import registry, get_weather, SYSTEM_PROMPT


class TestLiveWeatherRetrieval(unittest.TestCase):
    """
    Live API integration tests against Open-Meteo Geocoding & Forecast endpoints.
    Verifies real geocoding, temperature retrieval, humidity, precipitation probability,
    and daily forecast list dimensions for key destinations.
    """

    def test_live_weather_tokyo(self):
        """Verify real geocoding and 5-day forecast for Tokyo, Japan."""
        days = 5
        data = get_weather_data("Tokyo", days=days)

        self.assertIsInstance(data, dict)
        self.assertNotIn("error", data, f"Unexpected error returned for Tokyo: {data.get('error')}")

        # Location verification
        loc = data.get("location", {})
        self.assertEqual(loc.get("name"), "Tokyo")
        self.assertEqual(loc.get("country"), "Japan")
        self.assertAlmostEqual(loc.get("latitude", 0), 35.6895, delta=0.5)
        self.assertAlmostEqual(loc.get("longitude", 0), 139.6917, delta=0.5)

        # Current weather verification
        curr = data.get("current", {})
        self.assertIn("temperature_c", curr)
        self.assertIsInstance(curr["temperature_c"], (int, float))
        self.assertIn("humidity_pct", curr)
        self.assertIsInstance(curr["humidity_pct"], (int, float))
        self.assertTrue(0 <= curr["humidity_pct"] <= 100)
        self.assertIn("condition", curr)
        self.assertIsInstance(curr["condition"], str)
        self.assertGreater(len(curr["condition"]), 0)
        self.assertIn("weather_code", curr)
        self.assertIsInstance(curr["weather_code"], int)

        # Daily forecast verification
        daily = data.get("daily", [])
        self.assertIsInstance(daily, list)
        self.assertEqual(len(daily), days)

        for item in daily:
            self.assertIn("date", item)
            self.assertEqual(len(item["date"].split("-")), 3, f"Invalid ISO date format: {item['date']}")
            self.assertIn("condition", item)
            self.assertIsInstance(item["condition"], str)
            self.assertGreater(len(item["condition"]), 0)
            self.assertIn("temp_max_c", item)
            self.assertIsInstance(item["temp_max_c"], (int, float))
            self.assertIn("temp_min_c", item)
            self.assertIsInstance(item["temp_min_c"], (int, float))
            self.assertIn("precipitation_prob_pct", item)
            self.assertIsInstance(item["precipitation_prob_pct"], (int, float))
            self.assertTrue(0 <= item["precipitation_prob_pct"] <= 100)

    def test_live_weather_paris(self):
        """Verify real geocoding and 3-day forecast for Paris, France."""
        days = 3
        data = get_weather_data("Paris", days=days)

        self.assertIsInstance(data, dict)
        self.assertNotIn("error", data, f"Unexpected error returned for Paris: {data.get('error')}")

        loc = data.get("location", {})
        self.assertEqual(loc.get("name"), "Paris")
        self.assertEqual(loc.get("country"), "France")

        curr = data.get("current", {})
        self.assertIsInstance(curr.get("temperature_c"), (int, float))
        self.assertIsInstance(curr.get("condition"), str)

        daily = data.get("daily", [])
        self.assertEqual(len(daily), days)

    def test_live_weather_manali(self):
        """Verify real geocoding and 7-day forecast for Manali, India."""
        days = 7
        data = get_weather_data("Manali", days=days)

        self.assertIsInstance(data, dict)
        self.assertNotIn("error", data, f"Unexpected error returned for Manali: {data.get('error')}")

        loc = data.get("location", {})
        self.assertEqual(loc.get("name"), "Manali")
        self.assertEqual(loc.get("country"), "India")

        daily = data.get("daily", [])
        self.assertEqual(len(daily), days)


class TestWeatherConditionNormalization(unittest.TestCase):
    """
    Unit tests for WMO weather code interpretation and string normalization.
    """

    def test_wmo_code_known_mappings(self):
        """Test representative WMO codes mapped to descriptive strings."""
        expectations = {
            0: "Clear sky",
            1: "Mainly clear",
            2: "Partly cloudy",
            3: "Overcast",
            45: "Fog",
            48: "Depositing rime fog",
            51: "Light drizzle",
            53: "Moderate drizzle",
            55: "Dense drizzle",
            61: "Slight rain",
            63: "Moderate rain",
            65: "Heavy rain",
            71: "Slight snowfall",
            73: "Moderate snowfall",
            75: "Heavy snowfall",
            77: "Snow grains",
            80: "Slight rain showers",
            81: "Moderate rain showers",
            82: "Violent rain showers",
            85: "Slight snow showers",
            86: "Heavy snow showers",
            95: "Thunderstorm",
            96: "Thunderstorm with slight hail",
            99: "Thunderstorm with heavy hail",
        }
        for code, expected_text in expectations.items():
            normalized = normalize_weather_code(code)
            self.assertEqual(normalized, expected_text, f"WMO code {code} mismatch")

    def test_wmo_code_unknown_fallback(self):
        """Test fallback string when an unmapped WMO code is supplied."""
        self.assertEqual(normalize_weather_code(999), "Condition code 999")
        self.assertEqual(normalize_weather_code(-1), "Condition code -1")

    def test_wmo_code_none_fallback(self):
        """Test fallback string when None is provided as weather code."""
        self.assertEqual(normalize_weather_code(None), "Unknown conditions")

    def test_wmo_dictionary_integrity(self):
        """Verify the internal WMO dictionary has integer keys and non-empty strings."""
        self.assertIsInstance(WMO_WEATHER_CODES, dict)
        self.assertGreater(len(WMO_WEATHER_CODES), 20)
        for code, desc in WMO_WEATHER_CODES.items():
            self.assertIsInstance(code, int)
            self.assertIsInstance(desc, str)
            self.assertTrue(len(desc) > 0)


class TestWeatherForecastFormatting(unittest.TestCase):
    """
    Unit tests for text forecast synthesis (`get_weather_forecast_text`).
    """

    def test_get_weather_forecast_text_tokyo(self):
        """Verify text formatting contains destination, current conditions, and daily items."""
        text = get_weather_forecast_text("Tokyo", days=5)

        self.assertIsInstance(text, str)
        self.assertIn("Weather for Tokyo", text)
        self.assertIn("Japan", text)
        self.assertIn("- Current:", text)
        self.assertIn("°C", text)
        self.assertIn("Humidity:", text)
        self.assertIn("- 5-Day Forecast:", text)

        lines = text.strip().split("\n")
        self.assertGreaterEqual(len(lines), 7)  # Header, Current, Forecast header + 5 items

        # Check bullet format
        bullet_lines = [l for l in lines if l.strip().startswith("*")]
        self.assertEqual(len(bullet_lines), 5)
        for bl in bullet_lines:
            self.assertIn("High", bl)
            self.assertIn("Low", bl)
            self.assertIn("°C", bl)

    def test_get_weather_forecast_text_custom_days(self):
        """Verify text forecast adapts line count according to days parameter."""
        text = get_weather_forecast_text("Paris", days=2)
        self.assertIn("- 2-Day Forecast:", text)
        lines = [l for l in text.strip().split("\n") if l.strip().startswith("*")]
        self.assertEqual(len(lines), 2)


class TestWeatherErrorHandling(unittest.TestCase):
    """
    Error handling tests for invalid destinations, empty queries, and network faults.
    """

    def test_nonexistent_location_query(self):
        """Verify graceful error dictionary and text output for non-existent destination."""
        bad_dest = "NonExistentLocationXYZ123"
        data = get_weather_data(bad_dest)

        self.assertIsInstance(data, dict)
        self.assertIn("error", data)
        self.assertIn("Could not find coordinates", data["error"])

        text = get_weather_forecast_text(bad_dest)
        self.assertIsInstance(text, str)
        self.assertTrue(text.startswith("Weather information unavailable:"))
        self.assertIn(bad_dest, text)

    def test_empty_destination_query(self):
        """Verify error handling when an empty destination string is provided."""
        data = get_weather_data("")
        self.assertIsInstance(data, dict)
        self.assertIn("error", data)

        text = get_weather_forecast_text("")
        self.assertIsInstance(text, str)
        self.assertTrue(text.startswith("Weather information unavailable:"))

    def test_whitespace_destination_query(self):
        """Verify error handling when only whitespace is provided."""
        data = get_weather_data("   ")
        self.assertIsInstance(data, dict)
        self.assertIn("error", data)

    @patch("requests.get")
    def test_network_timeout_handling(self, mock_get):
        """Verify timeout exception is caught and formatted as an error message."""
        mock_get.side_effect = requests.exceptions.Timeout("Connection timed out")

        geo = geocode_location("Tokyo")
        self.assertIn("error", geo)
        self.assertTrue(
            "timed out" in geo["error"].lower() or "failed" in geo["error"].lower(),
            f"Expected timeout or failure error message, got: {geo['error']}",
        )

        data = get_weather_data("Tokyo")
        self.assertIn("error", data)

        text = get_weather_forecast_text("Tokyo")
        self.assertTrue(text.startswith("Weather information unavailable:"))

    @patch("requests.get")
    def test_http_500_response_handling(self, mock_get):
        """Verify non-200 HTTP responses are caught gracefully."""
        mock_res = MagicMock()
        mock_res.status_code = 500
        mock_get.return_value = mock_res

        geo = geocode_location("Tokyo")
        self.assertIn("error", geo)
        self.assertIn("HTTP 500", geo["error"])

        fc = fetch_forecast(35.68, 139.69)
        self.assertIn("error", fc)
        self.assertIn("HTTP 500", fc["error"])

    def test_non_string_destination_types_geocode(self):
        """Verify geocode_location gracefully rejects non-string destinations with error dict."""
        invalid_types = [12345, 12.34, ["Tokyo"], {"city": "Tokyo"}, True, None]
        for bad_dest in invalid_types:
            with self.subTest(destination=bad_dest):
                res = geocode_location(bad_dest)
                self.assertIsInstance(res, dict)
                self.assertIn("error", res)
                self.assertTrue(
                    "non-empty string" in res["error"].lower() or "string" in res["error"].lower(),
                    f"Expected string error message for input {bad_dest!r}, got: {res.get('error')}",
                )

    def test_non_string_destination_types_forecast_text(self):
        """Verify get_weather_forecast_text gracefully rejects non-string destinations."""
        invalid_types = [12345, 12.34, ["Tokyo"], {"city": "Tokyo"}, True, None]
        for bad_dest in invalid_types:
            with self.subTest(destination=bad_dest):
                text = get_weather_forecast_text(bad_dest)
                self.assertIsInstance(text, str)
                self.assertTrue(
                    text.startswith("Weather information unavailable:"),
                    f"Expected unavailable prefix for input {bad_dest!r}, got: {text}",
                )


class TestAIAgentToolRegistryIntegration(unittest.TestCase):
    """
    Integration tests verifying tool registration and execution in `ai_agent.py`.
    """

    def test_get_weather_in_registry(self):
        """Verify get_weather is registered in ai_agent.registry with required structure."""
        self.assertIn("get_weather", registry, "get_weather is not registered in ai_agent.registry")
        self.assertIn("function", registry["get_weather"])
        self.assertIn("schema", registry["get_weather"])
        self.assertTrue(callable(registry["get_weather"]["function"]))

    def test_get_weather_tool_schema(self):
        """Verify OpenAI tool definition schema conformance."""
        tool_entry = registry["get_weather"]
        schema = tool_entry["schema"]

        self.assertEqual(schema.get("type"), "function")
        fn = schema.get("function", {})
        self.assertEqual(fn.get("name"), "get_weather")
        self.assertTrue(len(fn.get("description", "")) > 10)

        params = fn.get("parameters", {})
        self.assertEqual(params.get("type"), "object")
        props = params.get("properties", {})
        self.assertIn("destination", props)
        self.assertEqual(props["destination"]["type"], "string")
        self.assertIn("days", props)
        self.assertEqual(props["days"]["type"], "integer")

        req = params.get("required", [])
        self.assertIn("destination", req)

    def test_invoke_registry_tool_function_tokyo(self):
        """Verify invoking the tool through registry['get_weather']['function'] succeeds."""
        func = registry["get_weather"]["function"]
        result = func({"destination": "Tokyo", "days": 3})

        self.assertIsInstance(result, str)
        self.assertIn("Weather for Tokyo", result)
        self.assertIn("- Current:", result)
        self.assertIn("- 3-Day Forecast:", result)

    def test_invoke_registry_tool_function_missing_destination(self):
        """Verify invoking without destination argument returns an error string."""
        func = registry["get_weather"]["function"]
        result = func({})

        self.assertIsInstance(result, str)
        self.assertTrue(
            "error" in result.lower() or "required" in result.lower(),
            f"Expected error message for missing destination, got: {result}",
        )

    def test_invoke_registry_tool_function_nonexistent_location(self):
        """Verify invoking with invalid destination returns error message via tool runner."""
        func = registry["get_weather"]["function"]
        result = func({"destination": "NonExistentLocationXYZ123"})

        self.assertIsInstance(result, str)
        self.assertTrue(result.startswith("Weather information unavailable:"))

    def test_invoke_registry_tool_function_integer_destination(self):
        """Verify invoking tool with integer destination returns error string without exception."""
        func = registry["get_weather"]["function"]
        result = func({"destination": 12345})

        self.assertIsInstance(result, str)
        self.assertTrue(
            "error" in result.lower() or "required" in result.lower() or "string" in result.lower(),
            f"Expected error message for integer destination, got: {result}",
        )

    def test_invoke_registry_tool_function_list_destination(self):
        """Verify invoking tool with list destination returns error string without exception."""
        func = registry["get_weather"]["function"]
        result = func({"destination": ["Tokyo"]})

        self.assertIsInstance(result, str)
        self.assertTrue(
            "error" in result.lower() or "required" in result.lower() or "string" in result.lower(),
            f"Expected error message for list destination, got: {result}",
        )

    def test_invoke_registry_tool_function_dict_destination(self):
        """Verify invoking tool with dict destination returns error string without exception."""
        func = registry["get_weather"]["function"]
        result = func({"destination": {"city": "Tokyo"}})

        self.assertIsInstance(result, str)
        self.assertTrue(
            "error" in result.lower() or "required" in result.lower() or "string" in result.lower(),
            f"Expected error message for dict destination, got: {result}",
        )

    def test_invoke_registry_tool_function_boolean_destination(self):
        """Verify invoking tool with boolean destination returns error string without exception."""
        func = registry["get_weather"]["function"]
        result = func({"destination": True})

        self.assertIsInstance(result, str)
        self.assertTrue(
            "error" in result.lower() or "required" in result.lower() or "string" in result.lower(),
            f"Expected error message for boolean destination, got: {result}",
        )

    def test_invoke_registry_tool_function_none_arguments(self):
        """Verify invoking tool with None arguments returns error string without exception."""
        func = registry["get_weather"]["function"]
        result = func(None)

        self.assertIsInstance(result, str)
        self.assertTrue(
            "error" in result.lower() or "required" in result.lower() or "argument" in result.lower(),
            f"Expected error message for None arguments, got: {result}",
        )

    def test_system_prompt_get_weather_sections(self):
        """Verify SYSTEM_PROMPT contains get_weather in all required sections."""
        sections = {
            s.split("\n")[0].strip(): "\n".join(s.split("\n")[1:])
            for s in SYSTEM_PROMPT.split("## ")
            if s.strip()
        }
        required_sections = ["What you can do", "Tools available", "Hard rules", "Behaviour"]
        for section in required_sections:
            self.assertIn(
                section,
                sections,
                f"Required section '{section}' not found in SYSTEM_PROMPT",
            )
            self.assertIn(
                "get_weather",
                sections[section],
                f"Tool name 'get_weather' missing from section '{section}' of SYSTEM_PROMPT",
            )


class TestOpenWeatherProviderIntegration(unittest.TestCase):
    """Verify OpenWeatherMap primary path and seamless Open-Meteo fallback."""

    def test_openweather_primary_and_extended_fallback(self):
        short_data = get_weather_data("Jaipur", days=5)
        self.assertNotIn("error", short_data)
        self.assertEqual(len(short_data["daily"]), 5)
        if os.getenv("OPENWEATHER_API_KEY"):
            self.assertEqual(short_data.get("provider"), "openweathermap")

        # Days > 5 exceeds OpenWeather free 5-day endpoint and falls back to Open-Meteo cleanly
        long_data = get_weather_data("Jaipur", days=7)
        self.assertNotIn("error", long_data)
        self.assertEqual(len(long_data["daily"]), 7)
        self.assertEqual(long_data.get("provider"), "open-meteo")


if __name__ == "__main__":
    unittest.main(verbosity=2)
