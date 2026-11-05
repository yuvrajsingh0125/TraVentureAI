"""
Weather provider integrating Open-Meteo Geocoding and Forecast APIs.
Provides coordinate resolution, multi-day weather forecasting, and WMO condition normalization.
"""
from typing import Any, Dict, Optional
import requests

GEOCODING_API_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API_URL = "https://api.open-meteo.com/v1/forecast"

# Comprehensive WMO 4677 Weather Interpretation Codes per Open-Meteo documentation
WMO_WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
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
    97: "Heavy thunderstorm",
    99: "Thunderstorm with heavy hail"
}


def normalize_weather_code(code: Optional[int]) -> str:
    """Normalize numeric WMO weather code into a readable condition description."""
    if code is None:
        return "Unknown conditions"
    return WMO_WEATHER_CODES.get(code, f"Condition code {code}")


def geocode_location(destination: str, timeout: float = 8.0) -> Dict[str, Any]:
    """
    Resolve destination name into geographical coordinates via Open-Meteo Geocoding API.
    Includes comma-separated fallback for composite destination names.
    """
    clean_query = destination.strip() if destination else ""
    if not clean_query:
        return {"error": "Destination name must be a non-empty string"}

    params = {
        "name": clean_query,
        "count": 1,
        "language": "en",
        "format": "json"
    }

    try:
        res = requests.get(GEOCODING_API_URL, params=params, timeout=timeout)
        if res.status_code != 200:
            return {"error": f"Geocoding service error (HTTP {res.status_code})"}
        data = res.json()
        results = data.get("results")

        # Fallback for composite queries like 'City, Country'
        if not results and "," in clean_query:
            fallback_query = clean_query.split(",")[0].strip()
            params["name"] = fallback_query
            res = requests.get(GEOCODING_API_URL, params=params, timeout=timeout)
            if res.status_code == 200:
                results = res.json().get("results")

        if not results:
            return {"error": f"Could not find coordinates for destination '{destination}'"}

        top = results[0]
        return {
            "name": top.get("name"),
            "latitude": top.get("latitude"),
            "longitude": top.get("longitude"),
            "country": top.get("country", ""),
            "admin1": top.get("admin1", ""),
            "timezone": top.get("timezone", "auto")
        }
    except requests.exceptions.Timeout:
        return {"error": f"Geocoding request timed out after {timeout} seconds"}
    except requests.exceptions.RequestException as e:
        return {"error": f"Geocoding network request failed: {str(e)}"}
    except Exception as e:
        return {"error": f"Geocoding failed: {str(e)}"}


def fetch_forecast(
    latitude: float,
    longitude: float,
    timezone: str = "auto",
    days: int = 5,
    timeout: float = 8.0
) -> Dict[str, Any]:
    """
    Fetch current and multi-day daily weather forecast from Open-Meteo Forecast API.
    Clamps forecast days between 1 and 16.
    """
    clamped_days = min(max(int(days), 1), 16)
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": "temperature_2m,relative_humidity_2m,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": timezone or "auto",
        "forecast_days": clamped_days
    }
    try:
        res = requests.get(FORECAST_API_URL, params=params, timeout=timeout)
        if res.status_code != 200:
            return {"error": f"Forecast service error (HTTP {res.status_code})"}
        return res.json()
    except requests.exceptions.Timeout:
        return {"error": f"Forecast request timed out after {timeout} seconds"}
    except requests.exceptions.RequestException as e:
        return {"error": f"Forecast network request failed: {str(e)}"}
    except Exception as e:
        return {"error": f"Forecast failed: {str(e)}"}


def get_weather_data(destination: str, days: int = 5) -> Dict[str, Any]:
    """
    High-level API combining geocoding and forecast retrieval with normalized conditions.
    """
    geo = geocode_location(destination)
    if "error" in geo:
        return geo

    fc = fetch_forecast(
        latitude=geo["latitude"],
        longitude=geo["longitude"],
        timezone=geo.get("timezone", "auto"),
        days=days
    )
    if "error" in fc:
        return fc

    current = fc.get("current", {})
    daily = fc.get("daily", {})

    current_code = current.get("weather_code")
    current_norm = {
        "temperature_c": current.get("temperature_2m"),
        "humidity_pct": current.get("relative_humidity_2m"),
        "weather_code": current_code,
        "condition": normalize_weather_code(current_code)
    }

    daily_norm = []
    dates = daily.get("time", [])
    codes = daily.get("weather_code", [])
    max_temps = daily.get("temperature_2m_max", [])
    min_temps = daily.get("temperature_2m_min", [])
    precip_probs = daily.get("precipitation_probability_max", [])

    for i in range(len(dates)):
        code = codes[i] if i < len(codes) else None
        daily_norm.append({
            "date": dates[i],
            "condition": normalize_weather_code(code),
            "temp_max_c": max_temps[i] if i < len(max_temps) else None,
            "temp_min_c": min_temps[i] if i < len(min_temps) else None,
            "precipitation_prob_pct": precip_probs[i] if i < len(precip_probs) else 0
        })

    return {
        "location": geo,
        "current": current_norm,
        "daily": daily_norm
    }


def get_weather_forecast_text(destination: str, days: int = 5) -> str:
    """
    Format weather data into concise, structured plain text for the AI agent.
    """
    data = get_weather_data(destination, days=days)
    if "error" in data:
        return f"Weather information unavailable: {data['error']}"

    loc = data["location"]
    curr = data["current"]
    daily_items = data.get("daily", [])

    country_str = f", {loc['country']}" if loc.get("country") else ""
    lines = [
        f"Weather for {loc.get('name')}{country_str}:",
        f"- Current: {curr.get('temperature_c')}°C, {curr.get('condition')} (Humidity: {curr.get('humidity_pct')}%)",
        f"- {len(daily_items)}-Day Forecast:"
    ]

    for item in daily_items:
        precip = f", {item['precipitation_prob_pct']}% rain prob" if item.get('precipitation_prob_pct') is not None else ""
        lines.append(
            f"  * {item['date']}: {item['condition']} | High {item['temp_max_c']}°C / Low {item['temp_min_c']}°C{precip}"
        )

    return "\n".join(lines)
