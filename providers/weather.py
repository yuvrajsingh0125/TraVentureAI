"""
Weather provider integrating OpenWeatherMap (primary when configured) and Open-Meteo
(geocoding + extended multi-day fallback). Provides coordinate resolution,
multi-day weather forecasting, and condition normalization.
"""
import logging
import os
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone as dt_timezone
from typing import Any, Dict, List, Optional
import requests

from config import OPENWEATHER_API_KEY

logger = logging.getLogger(__name__)

GEOCODING_API_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API_URL = "https://api.open-meteo.com/v1/forecast"
OPENWEATHER_CURRENT_URL = "https://api.openweathermap.org/data/2.5/weather"
OPENWEATHER_FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"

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


def normalize_weather_code(code: Optional[Any]) -> str:
    """Normalize numeric WMO weather code into a readable condition description."""
    if code is None:
        return "Unknown conditions"
    try:
        code_int = int(code)
        return WMO_WEATHER_CODES.get(code_int, f"Condition code {code}")
    except (ValueError, TypeError):
        return f"Condition code {code}"


def geocode_location(destination: str, timeout: float = 8.0) -> Dict[str, Any]:
    """
    Resolve destination name into geographical coordinates via Open-Meteo Geocoding API.
    Includes comma-separated fallback for composite destination names.
    """
    if not destination or not isinstance(destination, str) or not destination.strip():
        return {"error": "Destination name must be a non-empty string"}

    clean_query = destination.strip()

    try:
        req_timeout = float(timeout) if timeout is not None and float(timeout) > 0 else 8.0
    except (ValueError, TypeError):
        req_timeout = 8.0

    params = {
        "name": clean_query,
        "count": 1,
        "language": "en",
        "format": "json"
    }

    results = None
    for attempt in range(2):
        try:
            res = requests.get(GEOCODING_API_URL, params=params, timeout=req_timeout)
            if res.status_code == 200:
                results = res.json().get("results")
                # Fallback for composite queries like 'City, Country'
                if not results and "," in clean_query:
                    fallback_query = clean_query.split(",")[0].strip()
                    if fallback_query:
                        params["name"] = fallback_query
                        res = requests.get(GEOCODING_API_URL, params=params, timeout=req_timeout)
                        if res.status_code == 200:
                            results = res.json().get("results")
                break
            elif res.status_code != 200 and attempt == 1:
                return {"error": f"Geocoding service error (HTTP {res.status_code})"}
        except (requests.exceptions.Timeout, requests.exceptions.RequestException) as e:
            if attempt == 0:
                time.sleep(1)
                continue
            return {"error": f"Geocoding network request failed: {str(e)}"}
        except Exception as e:
            return {"error": f"Geocoding failed: {str(e)}"}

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
    try:
        lat = float(latitude)
        lon = float(longitude)
    except (ValueError, TypeError):
        return {"error": "Invalid latitude or longitude coordinates"}

    try:
        clamped_days = min(max(int(days), 1), 16) if days is not None else 5
    except (ValueError, TypeError):
        clamped_days = 5

    clean_tz = timezone if isinstance(timezone, str) and timezone.strip() else "auto"

    try:
        req_timeout = float(timeout) if timeout is not None and float(timeout) > 0 else 8.0
    except (ValueError, TypeError):
        req_timeout = 8.0

    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": clean_tz,
        "forecast_days": clamped_days
    }
    data = None
    for attempt in range(2):
        try:
            res = requests.get(FORECAST_API_URL, params=params, timeout=req_timeout)
            if res.status_code == 200:
                return res.json()
            elif res.status_code != 200 and attempt == 1:
                return {"error": f"Forecast service error (HTTP {res.status_code})"}
        except (requests.exceptions.Timeout, requests.exceptions.RequestException) as e:
            if attempt == 0:
                time.sleep(1)
                continue
            return {"error": f"Forecast network request failed: {str(e)}"}
        except Exception as e:
            return {"error": f"Forecast failed: {str(e)}"}


def _fetch_openweather(
    latitude: float,
    longitude: float,
    days: int = 5,
    timeout: float = 8.0
) -> Optional[Dict[str, Any]]:
    """
    Fetch current observation and up to 5-day forecast from OpenWeatherMap 2.5 APIs.
    Returns normalized {"current": ..., "daily": ...} or None if unavailable/insufficient.
    """
    api_key = OPENWEATHER_API_KEY or os.getenv("OPENWEATHER_API_KEY")
    if not api_key or days > 5:
        return None

    common_params = {
        "lat": latitude,
        "lon": longitude,
        "appid": api_key,
        "units": "metric",
    }

    try:
        curr_res = requests.get(OPENWEATHER_CURRENT_URL, params=common_params, timeout=timeout)
        fc_res = requests.get(OPENWEATHER_FORECAST_URL, params=common_params, timeout=timeout)
        if curr_res.status_code != 200 or fc_res.status_code != 200:
            return None

        curr_data = curr_res.json()
        fc_data = fc_res.json()

        weather_arr = curr_data.get("weather") or [{}]
        main_curr = curr_data.get("main") or {}
        desc = (weather_arr[0].get("description") or "Unknown conditions").capitalize()
        current_norm = {
            "temperature_c": main_curr.get("temp"),
            "humidity_pct": main_curr.get("humidity"),
            "weather_code": int(weather_arr[0].get("id", 0)),
            "condition": desc,
        }

        tz_offset = int((fc_data.get("city") or {}).get("timezone") or 0)
        grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for slot in fc_data.get("list") or []:
            dt_unix = slot.get("dt")
            if dt_unix is None:
                continue
            local_date = datetime.fromtimestamp(dt_unix + tz_offset, tz=dt_timezone.utc).strftime("%Y-%m-%d")
            grouped[local_date].append(slot)

        daily_norm: List[Dict[str, Any]] = []
        for date_str in sorted(grouped.keys())[:days]:
            slots = grouped[date_str]
            max_temps = [s["main"]["temp_max"] for s in slots if "main" in s and "temp_max" in s["main"]]
            min_temps = [s["main"]["temp_min"] for s in slots if "main" in s and "temp_min" in s["main"]]
            pops = [float(s.get("pop", 0)) for s in slots]
            conds = [
                (s["weather"][0].get("description") or "").capitalize()
                for s in slots
                if s.get("weather")
            ]
            top_cond = Counter(c for c in conds if c).most_common(1)[0][0] if conds else "Unknown conditions"
            daily_norm.append({
                "date": date_str,
                "condition": top_cond,
                "temp_max_c": round(max(max_temps), 1) if max_temps else None,
                "temp_min_c": round(min(min_temps), 1) if min_temps else None,
                "precipitation_prob_pct": int(round(max(pops) * 100)) if pops else 0,
            })

        if len(daily_norm) < days:
            return None

        return {"current": current_norm, "daily": daily_norm}
    except Exception as exc:
        logger.warning(f"OpenWeatherMap request failed, falling back to Open-Meteo: {exc}")
        return None


def get_weather_data(destination: str, days: int = 5) -> Dict[str, Any]:
    """
    High-level API combining geocoding and forecast retrieval with normalized conditions.
    Uses OpenWeatherMap when OPENWEATHER_API_KEY is available (<= 5 days), with Open-Meteo fallback.
    """
    geo = geocode_location(destination)
    if "error" in geo:
        return geo

    try:
        clamped_days = min(max(int(days), 1), 16) if days is not None else 5
    except (ValueError, TypeError):
        clamped_days = 5

    ow_data = _fetch_openweather(
        latitude=geo["latitude"],
        longitude=geo["longitude"],
        days=clamped_days,
    )
    if ow_data:
        return {
            "location": geo,
            "current": ow_data["current"],
            "daily": ow_data["daily"],
            "provider": "openweathermap",
        }

    fc = fetch_forecast(
        latitude=geo["latitude"],
        longitude=geo["longitude"],
        timezone=geo.get("timezone", "auto"),
        days=clamped_days
    )
    if "error" in fc:
        return fc

    current = fc.get("current") or {}
    daily = fc.get("daily") or {}

    current_code = current.get("weather_code")
    current_norm = {
        "temperature_c": current.get("temperature_2m"),
        "humidity_pct": current.get("relative_humidity_2m"),
        "weather_code": current_code,
        "condition": normalize_weather_code(current_code)
    }

    daily_norm = []
    dates = daily.get("time") or []
    codes = daily.get("weather_code") or []
    max_temps = daily.get("temperature_2m_max") or []
    min_temps = daily.get("temperature_2m_min") or []
    precip_probs = daily.get("precipitation_probability_max") or []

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
        "daily": daily_norm,
        "provider": "open-meteo",
    }


def get_weather_forecast_text(destination: str, days: int = 5) -> str:
    """
    Format weather data into concise, structured plain text for the AI agent.
    """
    data = get_weather_data(destination, days=days)
    if not isinstance(data, dict):
        return "Weather information unavailable: unexpected response"
    if "error" in data:
        return f"Weather information unavailable: {data['error']}"

    loc = data.get("location") or {}
    curr = data.get("current") or {}
    daily_items = data.get("daily") or []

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
