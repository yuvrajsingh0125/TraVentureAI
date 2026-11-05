"""
Stress-test harness for TraVentureAI Weather Provider and AI Agent Tool Registry.
Milestone 1 Empirical Challenger Verification.

Target locations tested:
- providers/weather.py
- ai_agent.py (get_weather and tool registry)

Coverage:
1. Unusual & extreme destinations (diacritics, remote places, island nations, composite names)
2. Boundary days inputs (0, -5, 1, 16, 25, 999) and API response safety
3. Malformed queries (empty strings, whitespace, punctuation, script injection, emoji, long strings)
4. Comprehensive WMO weather condition code normalization branches
5. AI Agent tool integration resilience
"""

import os
import sys
import unittest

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
from ai_agent import registry, get_weather


class TestUnusualExtremeDestinations(unittest.TestCase):
    """Stress tests on geographic extremes, non-ASCII diacritics, remote poles, and islands."""

    def test_diacritic_destinations(self):
        """Verify proper resolution and forecasting for cities with accented characters."""
        destinations = ["Reykjavík", "München", "São Paulo", "Zürich", "Curaçao"]
        for dest in destinations:
            with self.subTest(destination=dest):
                data = get_weather_data(dest, days=3)
                self.assertNotIn("error", data, f"Failed resolving diacritic destination '{dest}': {data.get('error')}")
                loc = data.get("location", {})
                self.assertIn("latitude", loc)
                self.assertIn("longitude", loc)
                self.assertTrue(-90.0 <= loc["latitude"] <= 90.0)
                self.assertTrue(-180.0 <= loc["longitude"] <= 180.0)
                curr = data.get("current", {})
                self.assertIn("temperature_c", curr)
                self.assertIsInstance(curr["temperature_c"], (int, float))
                daily = data.get("daily", [])
                self.assertEqual(len(daily), 3)

    def test_remote_destinations(self):
        """Verify resolution and forecasting for remote polar and southern regions."""
        destinations = ["Ushuaia", "Longyearbyen"]
        for dest in destinations:
            with self.subTest(destination=dest):
                data = get_weather_data(dest, days=2)
                self.assertNotIn("error", data, f"Failed resolving remote destination '{dest}': {data.get('error')}")
                curr = data.get("current", {})
                self.assertIn("temperature_c", curr)
                self.assertIsInstance(curr["temperature_c"], (int, float))

    def test_island_nations(self):
        """Verify resolution and forecasting for oceanic and island nations."""
        destinations = ["Fiji", "Maldives"]
        for dest in destinations:
            with self.subTest(destination=dest):
                data = get_weather_data(dest, days=2)
                self.assertNotIn("error", data, f"Failed resolving island destination '{dest}': {data.get('error')}")
                self.assertIn("location", data)
                self.assertIn("current", data)
                self.assertEqual(len(data.get("daily", [])), 2)

    def test_composite_queries(self):
        """Verify comma-separated city/country queries trigger fallback resolution."""
        composite_queries = [
            "Reykjavík, Iceland",
            "München, Germany",
            "São Paulo, Brazil",
            "Ushuaia, Argentina",
        ]
        for query in composite_queries:
            with self.subTest(query=query):
                data = get_weather_data(query, days=3)
                self.assertNotIn("error", data, f"Failed composite query '{query}': {data.get('error')}")


class TestBoundaryDays(unittest.TestCase):
    """Stress tests on boundary days parameter clamping and HTTP safety."""

    def test_boundary_days_clamping(self):
        """Verify boundary inputs (0, -5, 1, 16, 25, 999) clamp to valid range [1, 16]."""
        test_cases = [
            (0, 1),
            (-5, 1),
            (-999, 1),
            (1, 1),
            (7, 7),
            (16, 16),
            (25, 16),
            (999, 16),
        ]
        for input_days, expected_days in test_cases:
            with self.subTest(input_days=input_days, expected_days=expected_days):
                data = get_weather_data("Tokyo", days=input_days)
                self.assertNotIn("error", data, f"Encountered unexpected error for days={input_days}: {data.get('error')}")
                daily = data.get("daily", [])
                self.assertEqual(
                    len(daily),
                    expected_days,
                    f"Expected {expected_days} daily forecast items for input days={input_days}, got {len(daily)}",
                )

    def test_forecast_text_boundary_days(self):
        """Verify text forecast synthesis reflects clamped day counts."""
        test_cases = [
            (0, 1),
            (25, 16),
        ]
        for input_days, expected_days in test_cases:
            with self.subTest(input_days=input_days):
                text = get_weather_forecast_text("Paris", days=input_days)
                self.assertIn(f"- {expected_days}-Day Forecast:", text)
                bullet_lines = [l for l in text.strip().split("\n") if l.strip().startswith("*")]
                self.assertEqual(len(bullet_lines), expected_days)


class TestMalformedQueries(unittest.TestCase):
    """Stress tests on malformed input strings, symbols, injections, and empty inputs."""

    def test_empty_and_whitespace_queries(self):
        """Verify empty and whitespace strings return structured error dictionary."""
        inputs = ["", "   ", "\t\r\n", " \t \n "]
        for q in inputs:
            with self.subTest(query=repr(q)):
                geo = geocode_location(q)
                self.assertIn("error", geo)
                self.assertEqual(geo["error"], "Destination name must be a non-empty string")

                data = get_weather_data(q)
                self.assertIn("error", data)

                text = get_weather_forecast_text(q)
                self.assertTrue(text.startswith("Weather information unavailable:"))

    def test_special_characters_and_punctuation(self):
        """Verify punctuation-only and symbolic strings do not crash and report missing coordinates."""
        symbols = ["???", "---", "!@#$%^&*()", "   ,   "]
        for s in symbols:
            with self.subTest(symbol=s):
                data = get_weather_data(s)
                self.assertIn("error", data)
                self.assertIn("Could not find coordinates", data["error"])

                text = get_weather_forecast_text(s)
                self.assertTrue(text.startswith("Weather information unavailable:"))

    def test_injection_strings(self):
        """Verify SQL injection and XSS payloads are safely handled as unresolvable queries."""
        payloads = [
            "\"; DROP TABLE trips; --",
            "<script>alert('xss')</script>",
            "' OR '1'='1",
        ]
        for p in payloads:
            with self.subTest(payload=p):
                data = get_weather_data(p)
                self.assertIn("error", data)
                self.assertIn("Could not find coordinates", data["error"])

    def test_numeric_and_emoji_queries(self):
        """Verify emoji strings and invalid numbers fail gracefully or resolve cleanly."""
        data_emoji = get_weather_data("❄️🔥🚀")
        self.assertIn("error", data_emoji)
        self.assertIn("Could not find coordinates", data_emoji["error"])

        data_zero = get_weather_data("00000")
        self.assertIn("error", data_zero)
        self.assertIn("Could not find coordinates", data_zero["error"])

    def test_long_string_overflow(self):
        """Verify 1000-character string query is handled without crash or socket hang."""
        long_query = "A" * 1000
        data = get_weather_data(long_query)
        self.assertIn("error", data)


class TestWMOCodeNormalization(unittest.TestCase):
    """Stress tests on WMO weather condition code normalization completeness and edge values."""

    def test_all_defined_wmo_codes(self):
        """Verify each of the 29 defined WMO codes produces its non-empty descriptive condition."""
        for code, expected_name in WMO_WEATHER_CODES.items():
            with self.subTest(code=code):
                result = normalize_weather_code(code)
                self.assertEqual(result, expected_name)
                self.assertFalse(result.startswith("Condition code"))

    def test_unmapped_positive_integers(self):
        """Verify unmapped positive integer codes produce formatted fallback."""
        unmapped = [4, 10, 44, 50, 70, 98, 100, 999]
        for code in unmapped:
            with self.subTest(code=code):
                result = normalize_weather_code(code)
                self.assertEqual(result, f"Condition code {code}")

    def test_negative_integers(self):
        """Verify negative integers produce formatted fallback."""
        negatives = [-1, -50, -999]
        for code in negatives:
            with self.subTest(code=code):
                result = normalize_weather_code(code)
                self.assertEqual(result, f"Condition code {code}")

    def test_none_weather_code(self):
        """Verify None produces 'Unknown conditions'."""
        self.assertEqual(normalize_weather_code(None), "Unknown conditions")

    def test_non_integer_weather_code(self):
        """Verify string or float types passed to normalize_weather_code fall back cleanly."""
        self.assertEqual(normalize_weather_code("0"), "Clear sky")
        self.assertEqual(normalize_weather_code("invalid_code"), "Condition code invalid_code")
        self.assertEqual(normalize_weather_code(2.5), "Partly cloudy")


class TestAIAgentWeatherIntegration(unittest.TestCase):
    """Stress tests on AI agent tool invocation resilience and argument parsing."""

    def test_agent_tool_valid_call(self):
        """Verify get_weather with destination and custom days."""
        res = get_weather({"destination": "Tokyo", "days": 4})
        self.assertIsInstance(res, str)
        self.assertIn("Weather for Tokyo", res)
        self.assertIn("- 4-Day Forecast:", res)

    def test_agent_tool_missing_destination(self):
        """Verify get_weather without destination returns helpful error."""
        res = get_weather({})
        self.assertEqual(res, "Error: 'destination' parameter is required and must be a non-empty string for get_weather.")

    def test_agent_tool_empty_destination(self):
        """Verify get_weather with empty destination returns helpful error."""
        res = get_weather({"destination": ""})
        self.assertEqual(res, "Error: 'destination' parameter is required and must be a non-empty string for get_weather.")

    def test_agent_tool_string_days_parsing(self):
        """Verify get_weather safely parses string integers in days argument."""
        res = get_weather({"destination": "Tokyo", "days": "3"})
        self.assertIn("- 3-Day Forecast:", res)

    def test_agent_tool_invalid_days_fallback(self):
        """Verify get_weather falls back to default 5 days when days argument is invalid."""
        res = get_weather({"destination": "Tokyo", "days": "not-a-number"})
        self.assertIn("- 5-Day Forecast:", res)

    def test_agent_tool_none_days_fallback(self):
        """Verify get_weather falls back to default 5 days when days argument is None."""
        res = get_weather({"destination": "Tokyo", "days": None})
        self.assertIn("- 5-Day Forecast:", res)


if __name__ == "__main__":
    unittest.main(verbosity=2)
