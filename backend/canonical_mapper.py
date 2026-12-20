from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional, Tuple
from bson import ObjectId


_NUMBER_RE = re.compile(r"[\d,]+(?:\.\d+)?")

_DEFAULT_BUCKETS = {
    "transport": 0.0,
    "accommodation": 0.0,
    "food": 0.0,
    "activities": 0.0,
    "contingency": 0.0,
}

_PII_FIELDS = ("bookings", "favorites", "reviews")


def parse_iso_date(value: Any) -> Optional[datetime]:
    """Parse a YYYY-MM-DD or ISO-8601 date string (or datetime) into a UTC datetime, or None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    # Handle trailing 'Z'
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"

    try:
        dt = datetime.fromisoformat(text)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass

    # Fallback YYYY-MM-DD prefix if extra text exists
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", text)
    if m:
        try:
            dt = datetime.strptime(m.group(1), "%Y-%m-%d")
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _parse_numeric_amount(value: Any) -> Optional[float]:
    """Extract a non-negative float from ints, floats, or currency strings like '25,000 INR'."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        val = float(value)
        return val if val >= 0 else 0.0
    if isinstance(value, str):
        m = _NUMBER_RE.search(value)
        if m:
            try:
                val = float(m.group(0).replace(",", ""))
                return val if val >= 0 else 0.0
            except ValueError:
                return None
    return None


def _classify_budget_bucket(category_name: str) -> str:
    """Map free-text LLM budget category names to canonical 5-bucket keys."""
    name = (category_name or "").strip().lower()
    if any(k in name for k in ("accommodat", "hotel", "stay", "lodg", "hostel", "resort")):
        return "accommodation"
    if any(k in name for k in ("transport", "travel", "flight", "train", "taxi", "cab", "transit", "commute")):
        return "transport"
    if any(k in name for k in ("food", "dining", "meal", "eat", "restaurant", "cafe")):
        return "food"
    if any(k in name for k in ("activit", "sightseeing", "ticket", "entry", "tour", "attract", "experience")):
        return "activities"
    return "contingency"


def to_canonical_budget_breakdown(
    raw_budget_breakdown: Any,
    numeric_budget: Any = None,
) -> Tuple[Dict[str, Any], float]:
    """
    Normalize budgetBreakdown into canonical 5 numeric buckets plus optional metadata,
    and derive a non-negative numeric budget float.
    """
    buckets = dict(_DEFAULT_BUCKETS)
    raw = raw_budget_breakdown if isinstance(raw_budget_breakdown, dict) else {}

    # Preserve any existing top-level numeric bucket values as baseline
    for key in _DEFAULT_BUCKETS:
        parsed = _parse_numeric_amount(raw.get(key))
        if parsed is not None:
            buckets[key] = round(parsed, 2)

    categories = raw.get("categories")
    category_sum = 0.0
    if isinstance(categories, list) and categories:
        # Accumulate categories into the 5 canonical buckets
        cat_buckets = dict(_DEFAULT_BUCKETS)
        found_cat_amount = False
        for item in categories:
            if not isinstance(item, dict):
                continue
            amount = _parse_numeric_amount(item.get("estimatedAmount"))
            if amount is not None:
                found_cat_amount = True
                category_sum += amount
                bucket_key = _classify_budget_bucket(str(item.get("category") or ""))
                cat_buckets[bucket_key] = round(cat_buckets[bucket_key] + amount, 2)
        if found_cat_amount:
            buckets = cat_buckets

    explicit_budget = _parse_numeric_amount(numeric_budget)
    total_estimate_num = _parse_numeric_amount(raw.get("totalEstimate"))
    bucket_total = round(sum(buckets.values()), 2)

    if explicit_budget is not None and explicit_budget > 0:
        final_budget = round(explicit_budget, 2)
    elif total_estimate_num is not None and total_estimate_num > 0:
        final_budget = round(total_estimate_num, 2)
    elif category_sum > 0:
        final_budget = round(category_sum, 2)
    elif bucket_total > 0:
        final_budget = bucket_total
    elif explicit_budget is not None:
        final_budget = round(explicit_budget, 2)
    else:
        final_budget = 0.0

    result: Dict[str, Any] = dict(buckets)
    for meta_key in ("currency", "totalEstimate", "summary"):
        if raw.get(meta_key) is not None:
            result[meta_key] = raw.get(meta_key)
    if isinstance(categories, list):
        result["categories"] = categories

    return result, final_budget


def _map_activity_to_canonical(act: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(act, dict):
        if isinstance(act, str) and act.strip():
            name = act.strip()
            return {
                "activity": name,
                "location": name,
                "time": "",
                "category": "Sightseeing",
                "whyThisStop": "",
                "description": "",
            }
        return None

    name = (act.get("activity") or act.get("place") or act.get("location") or "").strip()
    if not name:
        return None

    reason = act.get("whyThisStop") if act.get("whyThisStop") is not None else act.get("reason")
    description = act.get("description") if act.get("description") is not None else (reason or "")

    mapped: Dict[str, Any] = {
        "activity": name,
        "location": (act.get("location") or name).strip(),
        "time": act.get("time") or "",
        "category": act.get("category") or act.get("type") or "Sightseeing",
        "whyThisStop": reason or "",
        "description": description,
    }
    if act.get("suggestedDuration") is not None:
        mapped["suggestedDuration"] = act["suggestedDuration"]
    if act.get("lat") is not None and act.get("lng") is not None:
        mapped["lat"] = act["lat"]
        mapped["lng"] = act["lng"]
    if act.get("geocodeSource") is not None:
        mapped["geocodeSource"] = act["geocodeSource"]
    return mapped


def to_canonical_daily_plan_and_stops(trip_plan: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Convert legacy TraVentureAI `tripPlan[]` (or partially canonical `dailyPlan[]`) into
    canonical `dailyPlan[]` and flattened top-level `stops[]`.
    """
    if not isinstance(trip_plan, list):
        return [], []

    daily_plan: List[Dict[str, Any]] = []
    flat_stops: List[Dict[str, Any]] = []

    for idx, raw_day in enumerate(trip_plan):
        if not isinstance(raw_day, dict):
            continue

        day_num = raw_day.get("day") if raw_day.get("day") is not None else raw_day.get("dayNumber", idx + 1)
        try:
            day_num = int(day_num)
        except (TypeError, ValueError):
            day_num = idx + 1

        day_type = raw_day.get("dayType")
        hub_area = raw_day.get("hubArea")
        title = raw_day.get("title") or day_type or hub_area or f"Day {day_num}"

        activities = []
        for raw_act in raw_day.get("activities") or []:
            mapped_act = _map_activity_to_canonical(raw_act)
            if mapped_act:
                activities.append(mapped_act)

        day_entry: Dict[str, Any] = {
            "day": day_num,
            "title": str(title),
            "activities": activities,
        }
        if day_type is not None:
            day_entry["dayType"] = day_type
        if raw_day.get("dayRole") is not None:
            day_entry["dayRole"] = raw_day["dayRole"]
        if hub_area is not None:
            day_entry["hubArea"] = hub_area
        if raw_day.get("estimatedTravelKm") is not None:
            day_entry["estimatedTravelKm"] = raw_day["estimatedTravelKm"]

        daily_plan.append(day_entry)

        for raw_stop in raw_day.get("stops") or []:
            if not isinstance(raw_stop, dict):
                continue
            stop_name = (raw_stop.get("name") or raw_stop.get("place") or "").strip()
            if not stop_name:
                continue
            stop_entry: Dict[str, Any] = {
                "name": stop_name,
                "notes": raw_stop.get("notes") if raw_stop.get("notes") is not None else (raw_stop.get("reason") or ""),
                "order": len(flat_stops),
                "day": raw_stop.get("day") if raw_stop.get("day") is not None else day_num,
            }
            for opt_key in ("time", "type", "lat", "lng", "geocodeSource"):
                if raw_stop.get(opt_key) is not None:
                    stop_entry[opt_key] = raw_stop[opt_key]
            flat_stops.append(stop_entry)

    return daily_plan, flat_stops


def to_canonical_trip_summary(
    daily_plan: List[Dict[str, Any]],
    route_overview: Optional[Dict[str, Any]] = None,
    dining_options: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Compute canonical `tripSummary` (`totalDistance`, `travelTime`, `mealsIncluded`, `highlights`)."""
    total_km = 0.0
    has_km = False
    highlights: List[str] = []

    for day in daily_plan or []:
        if not isinstance(day, dict):
            continue
        km = day.get("estimatedTravelKm")
        if isinstance(km, (int, float)) and not isinstance(km, bool):
            total_km += float(km)
            has_km = True
        for act in day.get("activities") or []:
            if len(highlights) >= 5:
                break
            if isinstance(act, dict):
                name = (act.get("activity") or act.get("place") or "").strip()
                if name and name not in highlights:
                    highlights.append(name)

    if not has_km and isinstance(route_overview, dict):
        ret_km = route_overview.get("returnDistanceKm")
        if isinstance(ret_km, (int, float)) and not isinstance(ret_km, bool):
            total_km = float(ret_km)
            has_km = True

    meals_included: List[str] = []
    if isinstance(dining_options, list):
        for d in dining_options[:5]:
            if isinstance(d, dict) and d.get("name"):
                meals_included.append(str(d["name"]))

    summary: Dict[str, Any] = {
        "totalDistance": f"{round(total_km, 1)} km" if has_km else "",
        "travelTime": "",
        "mealsIncluded": meals_included,
        "highlights": highlights,
    }
    return summary


def sanitize_bson(value: Any) -> Any:
    """Recursively convert BSON ObjectIds to str and datetimes to ISO strings."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    if isinstance(value, list):
        return [sanitize_bson(item) for item in value]
    if isinstance(value, dict):
        return {k: sanitize_bson(v) for k, v in value.items()}
    return value


def _format_duration_str(raw_duration: Any) -> str:
    if isinstance(raw_duration, str) and raw_duration.strip():
        m = re.search(r"\d+", raw_duration)
        if m:
            n = max(1, int(m.group(0)))
            return f"{n} Days"
        return raw_duration.strip()
    if isinstance(raw_duration, (int, float)) and not isinstance(raw_duration, bool):
        n = max(1, int(round(raw_duration)))
        return f"{n} Days"
    return "1 Days"


def serialize_canonical_trip(doc: Optional[Dict[str, Any]], include_plan: bool = False) -> Optional[Dict[str, Any]]:
    """
    Serialize a trip/itinerary MongoDB document into a canonical JSON-safe dictionary.
    Recursively sanitizes ObjectIds/datetimes and strips bookings/favorites/reviews PII.
    """
    if not doc:
        return None

    # Normalize dailyPlan / stops if reading a legacy tripPlan-only doc
    raw_daily_plan = doc.get("dailyPlan")
    raw_stops = doc.get("stops")
    if raw_daily_plan is None and isinstance(doc.get("tripPlan"), list):
        normalized_daily, normalized_stops = to_canonical_daily_plan_and_stops(doc.get("tripPlan"))
    else:
        normalized_daily = raw_daily_plan if isinstance(raw_daily_plan, list) else []
        normalized_stops = raw_stops if isinstance(raw_stops, list) else []

    raw_budget_bd = doc.get("budgetBreakdown")
    budget_bd, numeric_budget = to_canonical_budget_breakdown(raw_budget_bd, doc.get("budget"))

    created_at = doc.get("createdAt") if doc.get("createdAt") is not None else doc.get("created_at")
    updated_at = doc.get("updatedAt") if doc.get("updatedAt") is not None else created_at
    start_date = doc.get("startDate") if doc.get("startDate") is not None else doc.get("start_date")
    end_date = doc.get("endDate") if doc.get("endDate") is not None else doc.get("end_date")
    created_by = doc.get("createdBy") if doc.get("createdBy") is not None else doc.get("user_id")

    destination = doc.get("destination")
    duration_str = _format_duration_str(doc.get("duration"))

    raw_status = doc.get("status", "draft")
    ai_gen_status = doc.get("aiGenerationStatus")
    if ai_gen_status is None:
        if raw_status == "planning":
            ai_gen_status = "planning"
            raw_status = "draft"
        elif raw_status == "completed":
            ai_gen_status = "completed"
            raw_status = "draft"
        else:
            ai_gen_status = "idle"

    trip_summary = doc.get("tripSummary")
    if not isinstance(trip_summary, dict):
        trip_summary = to_canonical_trip_summary(
            normalized_daily,
            doc.get("routeOverview"),
            doc.get("diningOptions"),
        )

    serialized: Dict[str, Any] = {
        "_id": doc.get("_id"),
        "createdBy": created_by,
        "title": doc.get("title") or f"Trip to {destination or 'Unknown'}",
        "destination": destination,
        "origin": doc.get("origin"),
        "startDate": start_date,
        "endDate": end_date,
        "duration": duration_str,
        "budget": numeric_budget,
        "travelerCount": doc.get("travelerCount", 1),
        "category": doc.get("category", "leisure"),
        "travelStyle": doc.get("travelStyle", "balanced"),
        "transportMode": doc.get("transportMode", "mixed"),
        "accommodationType": doc.get("accommodationType", "hotel"),
        "description": doc.get("description", ""),
        "status": raw_status,
        "aiGenerationStatus": ai_gen_status,
        "isActive": doc.get("isActive", True),
        "destinationCoords": doc.get("destinationCoords"),
        "budgetBreakdown": budget_bd,
        "tripSummary": trip_summary,
        "recommendedStays": doc.get("recommendedStays") or [],
        "diningOptions": doc.get("diningOptions") or [],
        "routeOverview": doc.get("routeOverview"),
        "createdAt": created_at,
        "updatedAt": updated_at,
        "__v": doc.get("__v", 0),
    }

    if include_plan:
        serialized["dailyPlan"] = normalized_daily
        serialized["stops"] = normalized_stops

    # Ensure PII arrays are never present
    for pii_key in _PII_FIELDS:
        serialized.pop(pii_key, None)

    return sanitize_bson(serialized)
