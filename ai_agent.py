from config import openai_client
import contextvars
import datetime
import json
import math
import random
import re
import time
import requests
from bson import ObjectId
from backend.auth import (
    AuthContext,
    can_read_trip,
    can_write_trip,
    scoped_trip_filter,
)
from backend.canonical_mapper import (
    parse_iso_date,
    serialize_canonical_trip,
    to_canonical_budget_breakdown,
    to_canonical_daily_plan_and_stops,
    to_canonical_trip_summary,
)
from backend.mongo_writes import canonical_update_one, prepare_canonical_insert
from databases import itineraries_collection
from providers.maps import search_places, search_nearby, compute_route, fetch_place_details

_active_user_location = contextvars.ContextVar("_active_user_location", default=None)
_active_turn_trip_id = contextvars.ContextVar("_active_turn_trip_id", default=None)
_active_auth_context: contextvars.ContextVar[AuthContext | None] = contextvars.ContextVar(
    "_active_auth_context", default=None
)


def set_active_auth_context(auth: AuthContext | None):
    """Store request-scoped authenticated identity cleanly across tool turns."""
    return _active_auth_context.set(auth)


def get_active_auth_context() -> AuthContext | None:
    """Return the authenticated caller context for the current chat turn, if any."""
    return _active_auth_context.get()


def reset_active_auth_context(token):
    """Restore previous auth ContextVar token after chat turn completion."""
    _active_auth_context.reset(token)


def set_active_user_location(location):
    """Store request-scoped browser GPS coordinates cleanly across tool turns."""
    return _active_user_location.set(location)


def reset_active_user_location(token):
    """Restore previous location ContextVar token after chat turn completion."""
    _active_user_location.reset(token)


def set_active_turn_trip_id(trip_id):
    """Store request-scoped active trip ID touched/retrieved during chat turn."""
    return _active_turn_trip_id.set(trip_id)


def reset_active_turn_trip_id(token):
    """Restore previous turn trip ContextVar token after chat turn completion."""
    _active_turn_trip_id.reset(token)


def get_active_turn_trip_id():
    """Return the trip_id resolved during the current chat turn, if any."""
    return _active_turn_trip_id.get()

# db.select_collection('trips')


def _parse_duration_days(raw_duration, default=3):
    """Parse integer trip duration (1..21 days) from ints or strings like '7 days'."""
    if isinstance(raw_duration, (int, float)) and not isinstance(raw_duration, bool):
        val = int(round(raw_duration))
    elif isinstance(raw_duration, str):
        m = re.search(r"\d+", raw_duration)
        val = int(m.group(0)) if m else default
    else:
        val = default
    return max(1, min(val, 21))


def _haversine_km(lat1, lng1, lat2, lng2):
    """Great-circle distance between two lat/lng coordinates in kilometers."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _short_area_label(place_dict, fallback):
    """Extract a concise clean city/neighborhood label from a Google Places item."""
    addr = (place_dict or {}).get("address") or ""
    parts = [p.strip() for p in addr.split(",") if p.strip()]
    raw = parts[-3] if len(parts) >= 3 else (parts[0] if len(parts) >= 2 else ((place_dict or {}).get("name") or fallback))
    cleaned = re.sub(r"\s*\([^)]*\)", "", str(raw)).strip()
    return cleaned or fallback


def _resolve_anchor_point(location_name):
    """Resolve an anchor lat/lng dictionary via Google Places Text Search."""
    if not location_name:
        return None
    try:
        hits = search_places(query=location_name, max_results=1)
        if isinstance(hits, list) and hits:
            loc = hits[0].get("location") or {}
            if loc.get("latitude") is not None and loc.get("longitude") is not None:
                return {
                    "lat": float(loc["latitude"]),
                    "lng": float(loc["longitude"]),
                    "name": hits[0].get("name") or location_name,
                    "source": "google_places",
                }
    except Exception:
        pass
    return None


def _order_places_round_trip(places, anchor=None):
    """
    Order geolocated places using Nearest-Neighbor + 2-opt loop refinement so days
    progress smoothly and circle back near the anchor/departure hub by trip end.
    """
    valid = []
    for p in places or []:
        loc = p.get("location") or {}
        lat, lng = loc.get("latitude"), loc.get("longitude")
        if lat is not None and lng is not None and p.get("name"):
            valid.append({
                **p,
                "_lat": float(lat),
                "_lng": float(lng),
            })

    if len(valid) <= 2:
        return valid

    if anchor and "lat" in anchor and "lng" in anchor:
        start_lat, start_lng = float(anchor["lat"]), float(anchor["lng"])
    else:
        start_lat, start_lng = valid[0]["_lat"], valid[0]["_lng"]

    # Nearest-neighbor sequence starting closest to anchor
    remaining = list(valid)
    ordered = []
    cur_lat, cur_lng = start_lat, start_lng
    while remaining:
        best_idx = min(
            range(len(remaining)),
            key=lambda i: _haversine_km(cur_lat, cur_lng, remaining[i]["_lat"], remaining[i]["_lng"]),
        )
        nxt = remaining.pop(best_idx)
        ordered.append(nxt)
        cur_lat, cur_lng = nxt["_lat"], nxt["_lng"]

    # Bounded 2-opt uncrossing over the closed loop [anchor -> ordered -> anchor]
    n = len(ordered)
    if n >= 4:
        def _pt(idx):
            return (start_lat, start_lng) if idx < 0 or idx >= n else (ordered[idx]["_lat"], ordered[idx]["_lng"])

        improved = True
        passes = 0
        while improved and passes < 6:
            improved = False
            passes += 1
            for i in range(n - 1):
                for j in range(i + 1, n):
                    a_lat, a_lng = _pt(i - 1)
                    b_lat, b_lng = _pt(i)
                    c_lat, c_lng = _pt(j)
                    d_lat, d_lng = _pt(j + 1)
                    before = _haversine_km(a_lat, a_lng, b_lat, b_lng) + _haversine_km(c_lat, c_lng, d_lat, d_lng)
                    after = _haversine_km(a_lat, a_lng, c_lat, c_lng) + _haversine_km(b_lat, b_lng, d_lat, d_lng)
                    if after + 0.05 < before:
                        ordered[i : j + 1] = reversed(ordered[i : j + 1])
                        improved = True

    return ordered


def _cluster_places_into_days(ordered_places, duration, destination, anchor=None):
    """Partition loop-ordered places into `duration` contiguous daily clusters with travel distance."""
    n = len(ordered_places)
    clusters = []
    cursor = 0
    prev_lat = float(anchor["lat"]) if anchor and "lat" in anchor else None
    prev_lng = float(anchor["lng"]) if anchor and "lng" in anchor else None

    for day_idx in range(duration):
        remaining_days = duration - day_idx
        remaining_places = max(0, n - cursor)
        take = math.ceil(remaining_places / remaining_days) if remaining_places > 0 else 0
        day_places = ordered_places[cursor : cursor + take]
        cursor += take

        day_num = day_idx + 1
        day_role = "arrival" if day_num == 1 else ("return" if day_num == duration and duration > 1 else "explore")

        activities = []
        travel_km = 0.0
        for item in day_places:
            lat, lng = item["_lat"], item["_lng"]
            if prev_lat is not None and prev_lng is not None:
                travel_km += _haversine_km(prev_lat, prev_lng, lat, lng)
            prev_lat, prev_lng = lat, lng
            activities.append({
                "place": item["name"],
                "time": "",
                "type": "Sightseeing",
                "reason": f"Top-rated highlight ({item.get('rating', 'popular')}★) along the {destination} loop." if item.get("rating") else f"Recommended stop in {destination}.",
                "lat": round(lat, 6),
                "lng": round(lng, 6),
                "geocodeSource": "google_places",
            })

        if day_places:
            c_lat = sum(p["_lat"] for p in day_places) / len(day_places)
            c_lng = sum(p["_lng"] for p in day_places) / len(day_places)
            hub_area = _short_area_label(day_places[0], destination)
        elif anchor and "lat" in anchor and "lng" in anchor:
            c_lat, c_lng = float(anchor["lat"]), float(anchor["lng"])
            hub_area = destination
        else:
            c_lat, c_lng = None, None
            hub_area = destination

        # On final day, include distance returning to anchor/departure gateway
        if day_num == duration and anchor and "lat" in anchor and prev_lat is not None:
            travel_km += _haversine_km(prev_lat, prev_lng, float(anchor["lat"]), float(anchor["lng"]))

        clusters.append({
            "dayNumber": day_num,
            "dayType": "Arrival & Orientation" if day_role == "arrival" else ("Return Loop & Departure" if day_role == "return" else f"{hub_area} Exploration"),
            "dayRole": day_role,
            "hubArea": hub_area,
            "estimatedTravelKm": round(travel_km, 1),
            "centroid": {"lat": c_lat, "lng": c_lng} if c_lat is not None else None,
            "activities": activities,
            "stops": [],
        })

    return clusters


def _build_stay_hubs(day_clusters, destination, stay_shift_km=25.0):
    """
    Group consecutive days within `stay_shift_km` into Stay Hubs and attach real hotel picks
    whenever the trip shifts to a distant zone or needs a base stay.
    """
    if len(day_clusters) <= 1:
        return []

    hubs = []
    for day in day_clusters:
        cent = day.get("centroid")
        area = day.get("hubArea") or destination
        day_num = day["dayNumber"]

        if not hubs:
            hubs.append({
                "hubArea": area,
                "dayNumbers": [day_num],
                "distanceFromPreviousKm": 0.0,
                "centroid": cent,
            })
            continue

        prev_hub = hubs[-1]
        prev_cent = prev_hub.get("centroid")
        jump_km = 0.0
        if cent and prev_cent and cent.get("lat") is not None and prev_cent.get("lat") is not None:
            jump_km = _haversine_km(prev_cent["lat"], prev_cent["lng"], cent["lat"], cent["lng"])

        if jump_km >= stay_shift_km:
            hubs.append({
                "hubArea": area,
                "dayNumbers": [day_num],
                "distanceFromPreviousKm": round(jump_km, 1),
                "centroid": cent,
            })
        else:
            prev_hub["dayNumbers"].append(day_num)

    total_days = len(day_clusters)
    recommended = []
    for idx, hub in enumerate(hubs):
        days_list = hub["dayNumbers"]
        # Nights correspond to days covered before final departure day
        nights_start = days_list[0]
        nights_end = min(days_list[-1], total_days - 1) if days_list[-1] == total_days else days_list[-1]
        if nights_end < nights_start and idx == len(hubs) - 1 and len(hubs) > 1:
            # Final day transitioned back close to departure; attach return-area day/transit note
            nights_label = f"Day {nights_start} Departure Zone"
        elif nights_start == nights_end:
            nights_label = f"Night {nights_start}"
        else:
            nights_label = f"Nights {nights_start}–{nights_end}"

        if idx == 0:
            reason = f"Primary base stay near {hub['hubArea']} covering Days {days_list[0]}–{days_list[-1]}."
        else:
            reason = (
                f"Shifts ~{hub['distanceFromPreviousKm']} km from {hubs[idx - 1]['hubArea']} — "
                f"stay near {hub['hubArea']} so you aren't forced to commute back late."
            )

        cent = hub.get("centroid") or {}
        hotels_raw = []
        try:
            loc_bias = {"latitude": cent["lat"], "longitude": cent["lng"], "radius": 15000.0} if cent.get("lat") is not None else None
            q = f"hotels resorts near {hub['hubArea']}" if destination.lower() in hub["hubArea"].lower() else f"hotels resorts near {hub['hubArea']}, {destination}"
            hotels_raw = search_places(query=q, place_type="hotel", location=loc_bias, max_results=3)
        except Exception:
            hotels_raw = []

        hotels = []
        if isinstance(hotels_raw, list):
            for h in hotels_raw[:3]:
                if not isinstance(h, dict):
                    continue
                h_name = str(h.get("name") or "").strip()
                if not h_name:
                    continue
                hloc = h.get("location") or {}
                hotels.append({
                    "name": h_name,
                    "rating": h.get("rating"),
                    "priceLevel": h.get("price_level"),
                    "address": h.get("address"),
                    "lat": round(float(hloc["latitude"]), 6) if hloc.get("latitude") is not None else None,
                    "lng": round(float(hloc["longitude"]), 6) if hloc.get("longitude") is not None else None,
                    "googleMapsUrl": h.get("google_maps_url"),
                })

        recommended.append({
            "hubArea": hub["hubArea"],
            "dayNumbers": days_list,
            "nightsLabel": nights_label,
            "distanceFromPreviousKm": hub["distanceFromPreviousKm"],
            "reason": reason,
            "centerLat": round(float(cent["lat"]), 6) if cent.get("lat") is not None else None,
            "centerLng": round(float(cent["lng"]), 6) if cent.get("lng") is not None else None,
            "hotels": hotels,
        })

    return recommended


def _discover_zone_dining(stay_hubs, day_clusters, destination):
    """Fetch flexible curated dining options per geographic hub/zone without forcing fixed day times."""
    zones = []
    if stay_hubs:
        for hub in stay_hubs:
            zones.append({
                "area": hub["hubArea"],
                "dayNumbers": hub["dayNumbers"],
                "lat": hub.get("centerLat"),
                "lng": hub.get("centerLng"),
            })
    else:
        for d in day_clusters:
            cent = d.get("centroid") or {}
            zones.append({
                "area": d.get("hubArea") or destination,
                "dayNumbers": [d["dayNumber"]],
                "lat": cent.get("lat"),
                "lng": cent.get("lng"),
            })

    # Deduplicate nearby zones (< 8 km apart) and merge their dayNumbers
    merged_zones = []
    for z in zones:
        matched = None
        for m in merged_zones:
            if z.get("lat") is not None and m.get("lat") is not None:
                if _haversine_km(z["lat"], z["lng"], m["lat"], m["lng"]) < 8.0:
                    matched = m
                    break
            elif z["area"].lower() == m["area"].lower():
                matched = m
                break
        if matched:
            matched["dayNumbers"] = sorted(set(matched["dayNumbers"] + z["dayNumbers"]))
        else:
            merged_zones.append({**z, "dayNumbers": list(z["dayNumbers"])})

    seen_names = set()
    dining_options = []
    for z in merged_zones[:5]:
        loc_bias = {"latitude": z["lat"], "longitude": z["lng"], "radius": 8000.0} if z.get("lat") is not None else None
        q = f"popular restaurants cafes local food near {z['area']}, {destination}" if destination.lower() not in z["area"].lower() else f"popular restaurants cafes local food in {z['area']}"
        try:
            places = search_places(query=q, place_type="restaurant", location=loc_bias, max_results=4)
        except Exception:
            places = []
        if isinstance(places, list):
            for p in places:
                pname = p.get("name")
                if not pname or pname.lower() in seen_names:
                    continue
                seen_names.add(pname.lower())
                ploc = p.get("location") or {}
                dining_options.append({
                    "name": pname,
                    "area": z["area"],
                    "dayNumbers": z["dayNumbers"],
                    "priceLevel": p.get("price_level"),
                    "rating": p.get("rating"),
                    "address": p.get("address"),
                    "lat": round(float(ploc["latitude"]), 6) if ploc.get("latitude") is not None else None,
                    "lng": round(float(ploc["longitude"]), 6) if ploc.get("longitude") is not None else None,
                    "googleMapsUrl": p.get("google_maps_url"),
                })

    return dining_options


def _build_route_overview(day_clusters, anchor, origin_label, destination):
    """Build start-to-end return-loop summary so travelers see how they return safely."""
    start_hub = origin_label or (anchor.get("name") if isinstance(anchor, dict) and anchor.get("name") else destination)
    last_day = day_clusters[-1] if day_clusters else {}
    last_acts = last_day.get("activities") or []
    last_cent = last_day.get("centroid")
    end_hub = last_day.get("hubArea") or destination

    return_km = None
    if last_acts and anchor and anchor.get("lat") is not None:
        end_lat = last_acts[-1].get("lat")
        end_lng = last_acts[-1].get("lng")
        if end_lat is not None and end_lng is not None:
            return_km = round(_haversine_km(end_lat, end_lng, float(anchor["lat"]), float(anchor["lng"])), 1)
    elif last_cent and last_cent.get("lat") is not None and anchor and anchor.get("lat") is not None:
        return_km = round(_haversine_km(last_cent["lat"], last_cent["lng"], float(anchor["lat"]), float(anchor["lng"])), 1)

    if return_km is not None and return_km <= 12.0:
        guidance = f"Loop route finishes near {start_hub} (~{return_km} km from start) for an easy, unhurried return."
    elif return_km is not None:
        guidance = f"Ends around {end_hub} (~{return_km} km from {start_hub}); keep final-day timing flexible for your return transfer."
    else:
        guidance = f"Structured progression starting and wrapping up conveniently around {start_hub}."

    return {
        "startHub": start_hub,
        "endHub": end_hub,
        "originCoords": anchor if isinstance(anchor, dict) and anchor.get("lat") is not None else None,
        "returnDistanceKm": return_km,
        "returnGuidance": guidance,
    }


def outer_trip(arguments):
    auth = get_active_auth_context()
    if auth is None or not ObjectId.is_valid(auth.user_id):
        return "Authentication required to create or regenerate a trip."

    trip_id = arguments.get('trip_id')
    if trip_id:
        tid_str = str(trip_id).strip()
        if not ObjectId.is_valid(tid_str):
            return f"Invalid trip_id format: '{trip_id}'."
        oid = ObjectId(tid_str)
        existing_doc = itineraries_collection.find_one({'_id': oid})
        if not existing_doc:
            return f"Trip not found: {trip_id}"
        if not can_write_trip(existing_doc, auth):
            return "Permission denied: you do not have write access to this trip."
        canonical_update_one(
            itineraries_collection,
            {'_id': oid},
            set_fields={'aiGenerationStatus': 'planning'},
        )
        return generate_itinerary(tid_str, arguments)

    duration_int = _parse_duration_days(arguments.get('duration'), default=3)
    destination = arguments.get('destination')
    title = (arguments.get('title') or '').strip() or f"{duration_int}-Day {destination or 'Custom'} Trip"
    start_date = parse_iso_date(arguments.get('start_date') or arguments.get('startDate'))
    end_date = parse_iso_date(arguments.get('end_date') or arguments.get('endDate'))
    _, numeric_budget = to_canonical_budget_breakdown(None, arguments.get('budget'))

    valid_categories = {'adventure', 'cultural', 'leisure', 'business', 'wellness', 'family', 'other'}
    valid_styles = {'budget', 'balanced', 'premium'}
    valid_transport = {'walk', 'bicycle', 'public_transport', 'train', 'car', 'flight', 'mixed'}
    valid_accom = {'eco_lodge', 'homestay', 'hostel', 'hotel', 'resort', 'other'}

    cat_val = str(arguments.get('category') or '').strip().lower()
    style_val = str(arguments.get('travelStyle') or '').strip().lower()
    trans_val = str(arguments.get('transportMode') or '').strip().lower()
    accom_val = str(arguments.get('accommodationType') or '').strip().lower()

    doc = {
        'createdBy': ObjectId(auth.user_id),
        'title': title,
        'destination': destination,
        'origin': arguments.get('origin'),
        'description': (arguments.get('description') or '').strip(),
        'startDate': start_date,
        'endDate': end_date,
        'duration': f"{duration_int} Days",
        'budget': numeric_budget,
        'travelerCount': arguments.get('travelerCount', 1),
        'category': cat_val if cat_val in valid_categories else 'leisure',
        'travelStyle': style_val if style_val in valid_styles else 'balanced',
        'transportMode': trans_val if trans_val in valid_transport else 'mixed',
        'accommodationType': accom_val if accom_val in valid_accom else 'hotel',
        'status': 'draft',
        'aiGenerationStatus': 'planning',
        'isActive': True,
        'dailyPlan': [],
        'stops': [],
    }

    prepared_doc = prepare_canonical_insert(doc)
    result = itineraries_collection.insert_one(prepared_doc)
    trip_id = str(result.inserted_id)
    _active_turn_trip_id.set(trip_id)

    return generate_itinerary(trip_id, arguments)


def generate_itinerary(trip_id, arguments):
    auth = get_active_auth_context()
    if auth is None or not ObjectId.is_valid(auth.user_id):
        return "Authentication required to generate an itinerary."

    oid = ObjectId(trip_id) if isinstance(trip_id, str) and ObjectId.is_valid(trip_id) else trip_id
    _active_turn_trip_id.set(str(trip_id))

    destination = arguments.get('destination')
    raw_duration = arguments.get('duration')
    budget = arguments.get('budget', 'No budget specified')
    origin = arguments.get('origin')

    existing_doc = itineraries_collection.find_one({'_id': oid})
    if existing_doc:
        if not can_write_trip(existing_doc, auth):
            return "Permission denied: you do not have write access to this trip."
        destination = destination or existing_doc.get('destination')
        raw_duration = raw_duration or existing_doc.get('duration')
        origin = origin or existing_doc.get('origin')
        if budget == 'No budget specified':
            budget = existing_doc.get('budget', 'No budget specified')

    duration = _parse_duration_days(raw_duration, default=3)

    try:
        return _run_generate_itinerary(
            trip_id=trip_id,
            oid=oid,
            arguments=arguments,
            existing_doc=existing_doc,
            destination=destination,
            duration=duration,
            budget=budget,
            origin=origin,
        )
    except Exception as exc:
        if isinstance(oid, ObjectId):
            try:
                canonical_update_one(
                    itineraries_collection,
                    {'_id': oid, 'aiGenerationStatus': 'planning'},
                    set_fields={'aiGenerationStatus': 'failed'},
                )
            except Exception:
                pass
        return f"Failed to generate itinerary for trip ID: {trip_id}. Error: {str(exc)}. You can retry by calling outer_trip with trip_id='{trip_id}'."


def _run_generate_itinerary(
    trip_id,
    oid,
    arguments,
    existing_doc,
    destination,
    duration,
    budget,
    origin,
):
    # Stage 1: Discover real candidate places + resolve origin/destination anchor
    anchor = _resolve_anchor_point(origin) if origin else None
    dest_coords = _resolve_anchor_point(destination) if destination else None
    if anchor is None:
        anchor = dest_coords

    candidate_limit = min(20, max(8, duration * 3))
    raw_places = []
    try:
        raw_places = search_places(
            query=f"top tourist attractions landmarks things to do in {destination}",
            max_results=candidate_limit,
        )
    except Exception:
        raw_places = []

    if not isinstance(raw_places, list):
        raw_places = []

    # Stage 2: Order places as a smooth start-to-end return loop & partition across all `duration` days
    ordered_places = _order_places_round_trip(raw_places, anchor=anchor)
    day_clusters = _cluster_places_into_days(ordered_places, duration, destination, anchor=anchor)

    # Stage 3: Distance-triggered stay hubs (triggers new hub whenever jump >= 25 km)
    recommended_stays = _build_stay_hubs(day_clusters, destination, stay_shift_km=25.0)

    # Stage 4: Curated zone dining options (separate from strict day schedule)
    dining_options = _discover_zone_dining(recommended_stays, day_clusters, destination)

    # Stage 5: Start-to-end return overview
    route_overview = _build_route_overview(day_clusters, anchor, origin, destination)

    # Strip temporary centroid field before serialization / prompt building
    skeleton_for_prompt = [
        {
            "dayNumber": d["dayNumber"],
            "dayRole": d["dayRole"],
            "hubArea": d["hubArea"],
            "estimatedTravelKm": d["estimatedTravelKm"],
            "activities": [{"place": a["place"], "type": a["type"]} for a in d["activities"]],
        }
        for d in day_clusters
    ]

    prompt = f"""You are a master travel planner designing a complete, realistic {duration}-day itinerary for {destination}.
Origin / Return Anchor: {origin or destination}
Target Budget: {budget}
Return Loop Guidance: {route_overview.get('returnGuidance')}

We have ALREADY clustered real attractions by geographic distance into EXACTLY {duration} days:
{json.dumps(skeleton_for_prompt, indent=2)}

Nearby Stay Hubs:
{json.dumps([{'hubArea': h['hubArea'], 'nightsLabel': h['nightsLabel'], 'reason': h['reason']} for h in recommended_stays], indent=2)}

RULES (FOLLOW STRICTLY):
1. Return valid JSON ONLY with keys: "description", "tripPlan", "budgetBreakdown".
2. "tripPlan" MUST contain ALL {duration} days (dayNumber 1 through {duration}) — NEVER stop at 3 days.
3. Preserve each day's grouped attractions and keep exact English "place" names verbatim so map coordinates stay aligned; ONLY add concise sightseeing activities if a day's activities list is empty, keeping them near that day's hubArea.
4. DO NOT put restaurants or meals inside "stops" unless strictly an en-route scenic viewpoint or transit transfer — dining recommendations are already presented separately so travelers can eat flexibly near each zone! Leave "stops": [].
5. Use relaxed flexible time blocks (e.g. "Morning (9:30 AM - 12:30 PM)") instead of rigid minute schedules, especially on the final return day.
6. Provide a realistic "budgetBreakdown" tailored to "{budget}" (or sensible mid-range local currency estimate if no budget given) with keys:
   - "currency": e.g. "INR" or "USD"
   - "totalEstimate": string total
   - "summary": 1-sentence budget allocation summary
   - "categories": list of 4-5 objects {{"category": str, "estimatedAmount": str, "percentage": number, "notes": str}} covering Accommodation, Local Transport, Food & Dining, Activities & Tickets, and Buffer/Misc.

Expected JSON format:
{{
  "description": "2-sentence overview highlighting pace and easy return loop",
  "tripPlan": [
    {{
      "dayNumber": 1,
      "dayType": "Short evocative theme",
      "activities": [{{"place": "Exact place name", "time": "Flexible window", "type": "Sightseeing/Heritage/Nature", "reason": "Why it fits this cluster"}}],
      "stops": []
    }}
  ],
  "budgetBreakdown": {{
    "currency": "INR",
    "totalEstimate": "...",
    "summary": "...",
    "categories": [...]
  }}
}}"""

    # Preserve coord lookup by lowercase place name so coordinates survive LLM text refinement
    coord_lookup = {}
    for d in day_clusters:
        for a in d["activities"]:
            coord_lookup[a["place"].lower()] = {
                "lat": a.get("lat"),
                "lng": a.get("lng"),
                "geocodeSource": a.get("geocodeSource"),
            }

    last_error = None
    parsed_response = None
    for attempt in range(2):
        try:
            response = openai_client.chat.completions.create(
                model="gemini-3.5-flash-lite",
                messages=[{"role": "user", "content": prompt}]
            )
            llm_output = json.loads(response.model_dump_json(indent=2))
            content = llm_output['choices'][0]['message']['content']
            raw_content = content.strip()
            if raw_content.startswith("```"):
                raw_content = raw_content.split("\n", 1)[1] if "\n" in raw_content else raw_content[3:]
            if raw_content.endswith("```"):
                raw_content = raw_content.rsplit("```", 1)[0]
            parsed_response = json.loads(raw_content.strip())
            break
        except Exception as e:
            last_error = e
            if attempt == 0:
                time.sleep(2)

    if parsed_response is None:
        canonical_update_one(
            itineraries_collection,
            {'_id': oid},
            set_fields={'aiGenerationStatus': 'failed'},
        )
        return f"Failed to generate itinerary for trip ID: {trip_id}. Error: {str(last_error)}. You can retry by calling outer_trip with trip_id='{trip_id}'."

    raw_plan = parsed_response.get('tripPlan', parsed_response) if isinstance(parsed_response, dict) else parsed_response
    if not isinstance(raw_plan, list):
        raw_plan = []

    llm_days_by_num = {}
    for idx, d in enumerate(raw_plan):
        if isinstance(d, dict):
            dnum = _parse_duration_days(d.get('dayNumber', idx + 1), default=idx + 1)
            llm_days_by_num[dnum] = d

    # Reconcile with deterministic clusters to guarantee ALL `duration` days + preserved coordinates/distances
    final_plan = []
    for base_day in day_clusters:
        dnum = base_day["dayNumber"]
        llm_day = llm_days_by_num.get(dnum, {})
        llm_acts = llm_day.get("activities") if isinstance(llm_day.get("activities"), list) and llm_day.get("activities") else base_day["activities"]

        merged_acts = []
        for act in llm_acts:
            if not isinstance(act, dict) or not act.get("place"):
                continue
            pname = act["place"]
            known = coord_lookup.get(pname.lower())
            merged_acts.append({
                "place": pname,
                "time": act.get("time") or "",
                "type": act.get("type") or "Sightseeing",
                "reason": act.get("reason") or "",
                **({"lat": known["lat"], "lng": known["lng"], "geocodeSource": known["geocodeSource"]} if known and known.get("lat") is not None else {}),
            })

        final_plan.append({
            "dayNumber": dnum,
            "dayType": llm_day.get("dayType") or base_day["dayType"],
            "dayRole": base_day["dayRole"],
            "hubArea": base_day["hubArea"],
            "estimatedTravelKm": base_day["estimatedTravelKm"],
            "activities": merged_acts if merged_acts else base_day["activities"],
            "stops": [],
        })

    budget_breakdown = parsed_response.get("budgetBreakdown") if isinstance(parsed_response, dict) else None
    description = parsed_response.get("description") if isinstance(parsed_response, dict) else None

    canonical_daily_plan, canonical_stops = to_canonical_daily_plan_and_stops(final_plan)
    canonical_budget_bd, numeric_budget = to_canonical_budget_breakdown(budget_breakdown, budget)
    trip_summary = to_canonical_trip_summary(canonical_daily_plan, route_overview, dining_options)

    update_fields = {
        "duration": f"{duration} Days",
        "dailyPlan": canonical_daily_plan,
        "stops": canonical_stops,
        "budget": numeric_budget,
        "budgetBreakdown": canonical_budget_bd,
        "tripSummary": trip_summary,
        "recommendedStays": recommended_stays,
        "diningOptions": dining_options,
        "routeOverview": route_overview,
        "aiGenerationStatus": "completed",
    }
    if not existing_doc or existing_doc.get("status") not in ("published", "archived"):
        update_fields["status"] = "draft"
    if dest_coords:
        update_fields["destinationCoords"] = dest_coords
    if isinstance(description, str) and description.strip():
        update_fields["description"] = description.strip()

    canonical_update_one(itineraries_collection, {'_id': oid}, set_fields=update_fields)
    _active_turn_trip_id.set(str(trip_id))
    return (
        f"Trip itinerary generated and saved successfully for trip ID: {trip_id} "
        f"({duration} days, {len(recommended_stays)} stay hubs, {len(dining_options)} zone dining picks, with budget breakdown)."
    )

def get_itinerary(arguments):
    auth = get_active_auth_context()
    if auth is None or not ObjectId.is_valid(auth.user_id):
        return "Authentication required to retrieve trips."

    arguments = arguments or {}
    trip_id_arg = arguments.get("trip_id")
    query = {}

    if trip_id_arg:
        tid_str = str(trip_id_arg).strip()
        if not ObjectId.is_valid(tid_str):
            return f"Invalid trip_id format: '{tid_str}'."
        query["_id"] = ObjectId(tid_str)
    else:
        for key, value in arguments.items():
            if value is not None and value != "":
                if isinstance(value, str):
                    query[key] = {"$regex": f"{value}", "$options": "i"}
                else:
                    query[key] = value

    scope_filter = scoped_trip_filter(auth)
    if scope_filter:
        query = {"$and": [query, scope_filter]} if query else dict(scope_filter)

    print(f"[LOG-get_itinerary] Query: {query}")
    trips = list(itineraries_collection.find(query))
    if trip_id_arg and trips and not can_read_trip(trips[0], auth):
        return "Permission denied: you do not have access to this trip."

    if len(trips) == 0:
        return f"No trips found matching your request for {arguments.get('destination', 'the specified destination')}."

    elif len(trips) == 1:
        trip = serialize_canonical_trip(trips[0], include_plan=True)
        trip_id_str = trip.get('_id')
        _active_turn_trip_id.set(trip_id_str)
        lines = [
            f"Trip ID: {trip_id_str}",
            f"Title: {trip.get('title')}",
            f"Destination: {trip.get('destination')}",
            f"Duration: {trip.get('duration')}",
        ]
        if trip.get('origin'):
            lines.append(f"Origin / Departure Anchor: {trip.get('origin')}")
        if trip.get('budget'):
            lines.append(f"Budget: {trip.get('budget')}")
        if trip.get('startDate') and trip.get('endDate'):
            lines.append(f"Dates: {trip.get('startDate')} to {trip.get('endDate')}")
        if trip.get('description'):
            lines.append(f"Description: {trip.get('description')}")

        route_overview = trip.get('routeOverview')
        if isinstance(route_overview, dict) and route_overview.get('returnGuidance'):
            lines.append(f"Route & Return Path: {route_overview.get('returnGuidance')}")

        budget_bd = trip.get('budgetBreakdown')
        if isinstance(budget_bd, dict):
            lines.append(f"\nBudget Breakdown ({budget_bd.get('totalEstimate') or trip.get('budget', 0)}):")
            for cat in budget_bd.get('categories', []):
                if isinstance(cat, dict):
                    lines.append(f"- {cat.get('category')}: {cat.get('estimatedAmount')} ({cat.get('notes', '')})")

        daily_plan = trip.get('dailyPlan') or []
        stops_list = trip.get('stops') or []
        stops_by_day = {}
        unassigned_stops = []
        for s in stops_list:
            if isinstance(s, dict):
                s_day = s.get('day')
                if s_day is not None:
                    stops_by_day.setdefault(s_day, []).append(s)
                else:
                    unassigned_stops.append(s)

        if daily_plan:
            lines.append("\nItinerary Plan:")
            for day in daily_plan:
                day_num = day.get('day', '')
                day_title = day.get('title', '')
                dist_str = f" (~{day.get('estimatedTravelKm')} km)" if day.get('estimatedTravelKm') is not None else ""
                lines.append(f"\nDay {day_num}: {day_title}{dist_str}")

                activities = day.get('activities', [])
                if activities:
                    lines.append("Activities:")
                    for act in activities:
                        if isinstance(act, dict):
                            place = act.get('activity') or act.get('location') or ''
                            time_val = act.get('time', '')
                            act_type = act.get('category', '')
                            reason = act.get('whyThisStop') or act.get('description') or ''
                            time_str = f"{time_val} - " if time_val else ""
                            type_str = f" ({act_type})" if act_type else ""
                            reason_str = f": {reason}" if reason else ""
                            lines.append(f"- {time_str}{place}{type_str}{reason_str}")
                        else:
                            lines.append(f"- {act}")

                day_stops = stops_by_day.get(day_num, [])
                if day_stops:
                    lines.append("Stops / Meals:")
                    for stop in day_stops:
                        stop_name = stop.get('name', '')
                        time_val = stop.get('time', '')
                        stop_type = stop.get('type', '')
                        notes = stop.get('notes', '')
                        time_str = f"{time_val} - " if time_val else ""
                        type_str = f" ({stop_type})" if stop_type else ""
                        notes_str = f": {notes}" if notes else ""
                        lines.append(f"- {time_str}{stop_name}{type_str}{notes_str}")
        else:
            lines.append("\nNo itinerary plan details found for this trip.")

        if unassigned_stops:
            lines.append("\nAdditional Stops:")
            for stop in unassigned_stops:
                lines.append(f"- {stop.get('name', '')}")

        stays = trip.get('recommendedStays') or []
        if stays:
            lines.append("\nRecommended Stay Hubs:")
            for hub in stays:
                hotel_names = ", ".join(h.get("name", "") for h in hub.get("hotels", []) if h.get("name"))
                lines.append(f"- {hub.get('nightsLabel', '')} near {hub.get('hubArea')}: {hub.get('reason', '')} ({hotel_names})")

        dining = trip.get('diningOptions') or []
        if dining:
            lines.append("\nFlexible Places to Eat (Near Route Zones):")
            for d in dining[:10]:
                lines.append(f"- {d.get('name')} ({d.get('area', '')}, Days {d.get('dayNumbers', [])})")

        return "\n".join(lines)

    else:
        lines = [f"Found {len(trips)} trips matching your request. Please specify which one you would like to view:"]
        for i, raw_trip in enumerate(trips, 1):
            trip = serialize_canonical_trip(raw_trip, include_plan=False)
            trip_id_str = trip.get('_id')
            title = trip.get('title', 'Untitled Trip')
            dest = trip.get('destination', 'Unknown')
            duration = trip.get('duration', 'N/A')
            dates = f"{trip.get('startDate')} to {trip.get('endDate')}" if trip.get('startDate') else "Dates not set"
            lines.append(f"{i}. [ID: {trip_id_str}] {title} - {dest} ({duration}, {dates})")
        return "\n".join(lines)


_PROTECTED_TRIP_FIELDS = {
    "_id",
    "createdBy",
    "user_id",
    "bookings",
    "favorites",
    "reviews",
    "isActive",
    "status",
    "createdAt",
    "__v",
}

_EDITABLE_TRIP_FIELDS = {
    "title",
    "destination",
    "origin",
    "startDate",
    "endDate",
    "duration",
    "budget",
    "travelerCount",
    "category",
    "travelStyle",
    "transportMode",
    "accommodationType",
    "description",
}

_FIELD_ALIASES = {
    "start_date": "startDate",
    "end_date": "endDate",
}


def _canonicalize_activity_patch(activity_data):
    """Map legacy/canonical activity payload keys onto canonical dailyPlan activity fields."""
    mapped = {}
    if not isinstance(activity_data, dict):
        return mapped
    act_name = activity_data.get("activity") if activity_data.get("activity") is not None else activity_data.get("place")
    if act_name is not None:
        mapped["activity"] = str(act_name).strip()
        mapped["location"] = str(activity_data.get("location") or act_name).strip()
    elif activity_data.get("location") is not None:
        mapped["location"] = str(activity_data["location"]).strip()
    if activity_data.get("time") is not None:
        mapped["time"] = activity_data["time"]
    cat_val = activity_data.get("category") if activity_data.get("category") is not None else activity_data.get("type")
    if cat_val is not None:
        mapped["category"] = cat_val
    why_val = activity_data.get("whyThisStop") if activity_data.get("whyThisStop") is not None else activity_data.get("reason")
    if why_val is not None:
        mapped["whyThisStop"] = why_val
        if activity_data.get("description") is None:
            mapped["description"] = why_val
    if activity_data.get("description") is not None:
        mapped["description"] = activity_data["description"]
    for opt_key in ("suggestedDuration", "lat", "lng", "geocodeSource"):
        if activity_data.get(opt_key) is not None:
            mapped[opt_key] = activity_data[opt_key]
    return mapped


def _stop_matches(stop_item, target_name, target_day):
    """Match a top-level stop by name (+ day when both specify day)."""
    if not isinstance(stop_item, dict):
        return False
    name_match = (stop_item.get("name") == target_name) or (stop_item.get("place") == target_name)
    if not name_match:
        return False
    if target_day is not None and stop_item.get("day") is not None:
        return stop_item.get("day") == target_day
    return True


def _resequence_stops(stops):
    for idx, stop in enumerate(stops):
        if isinstance(stop, dict):
            stop["order"] = idx
    return stops


def update_itinerary(arguments=None, **kwargs):
    auth = get_active_auth_context()
    if auth is None or not ObjectId.is_valid(auth.user_id):
        return {"status": "error", "message": "Authentication required."}

    trips = itineraries_collection

    params = dict(arguments or {})
    params.update(kwargs)

    trip_id = params.get('trip_id')
    operation = params.get('operation')
    day_number = params.get('day_number')
    array_target = params.get('array_target')
    place = params.get('place')
    activity_data = params.get('activity_data') or {}
    field_name = params.get('field_name')
    field_value = params.get('field_value')

    try:
        oid = ObjectId(trip_id)
    except Exception:
        return {"status": "error", "message": f"Invalid trip_id format: {trip_id}"}

    _active_turn_trip_id.set(str(oid))

    doc = trips.find_one({"_id": oid})
    if not doc:
        return {"status": "error", "message": f"Trip not found: {trip_id}"}

    if not can_write_trip(doc, auth):
        return {"status": "error", "message": "Permission denied: you do not have write access to this trip."}

    write_filter = (
        {"_id": oid}
        if auth.role in ("admin", "superadmin")
        else {"_id": oid, "createdBy": ObjectId(auth.user_id)}
    )

    if operation == "update_field":
        if not isinstance(field_name, str) or not field_name.strip():
            return {"status": "error", "message": "Field name must be a non-empty string."}

        if (
            "." in field_name
            or "$" in field_name
            or any(ch.isspace() for ch in field_name)
            or field_name.startswith("_")
        ):
            return {"status": "error", "message": f"Field '{field_name}' cannot be modified."}

        root_field = field_name.split(".")[0]
        normalized_field = _FIELD_ALIASES.get(field_name, field_name)
        if root_field in _PROTECTED_TRIP_FIELDS or normalized_field not in _EDITABLE_TRIP_FIELDS:
            return {"status": "error", "message": f"Field '{field_name}' cannot be modified."}

        target_field = normalized_field
        target_value = field_value

        if normalized_field in ("startDate", "endDate"):
            target_value = parse_iso_date(field_value)
        elif normalized_field == "duration":
            d_int = _parse_duration_days(field_value, default=max(1, len(doc.get("dailyPlan") or []) or 1))
            target_value = f"{d_int} Days"
        elif normalized_field == "budget":
            _, numeric_budget = to_canonical_budget_breakdown(doc.get("budgetBreakdown"), field_value)
            target_value = numeric_budget
        elif normalized_field == "travelerCount":
            try:
                target_value = max(1, min(int(field_value), 50))
            except (TypeError, ValueError):
                return {"status": "error", "message": "Invalid travelerCount value."}

        result = canonical_update_one(trips, write_filter, set_fields={target_field: target_value})
        if result.modified_count == 0 and result.matched_count == 0:
            return {"status": "error", "message": "No document was updated."}
        return {"status": "success", "operation": operation}

    # Normalize working dailyPlan / stops from doc (supporting legacy fallback)
    if doc.get("dailyPlan") is None and isinstance(doc.get("tripPlan"), list):
        daily_plan, legacy_stops = to_canonical_daily_plan_and_stops(doc["tripPlan"])
        stops = list(doc.get("stops") or legacy_stops)
    else:
        daily_plan = list(doc.get("dailyPlan") or [])
        stops = list(doc.get("stops") or [])

    if array_target == "activities":
        try:
            day_num = int(day_number)
        except (TypeError, ValueError):
            return {"status": "error", "message": f"Invalid day_number: {day_number}"}

        target_idx = next(
            (i for i, d in enumerate(daily_plan) if isinstance(d, dict) and d.get("day") == day_num),
            None,
        )
        if target_idx is None and 1 <= day_num <= len(daily_plan):
            target_idx = day_num - 1

        if operation == "add":
            if target_idx is None:
                if day_num == len(daily_plan) + 1 and day_num >= 1:
                    daily_plan.append({"day": day_num, "title": f"Day {day_num}", "activities": []})
                    target_idx = len(daily_plan) - 1
                else:
                    return {
                        "status": "error",
                        "message": f"Day {day_num} is out of range for {len(daily_plan)}-day dailyPlan.",
                    }

            day_acts = list(daily_plan[target_idx].get("activities") or [])
            patch = _canonicalize_activity_patch(activity_data)
            act_name = patch.get("activity") or patch.get("location") or ""
            if not act_name:
                return {"status": "error", "message": "Activity 'place' or 'activity' is required."}

            if act_name:
                for act in day_acts:
                    if isinstance(act, dict) and (
                        act.get("activity") == act_name
                        or act.get("location") == act_name
                        or act.get("place") == act_name
                    ):
                        act.update(patch)
                        daily_plan[target_idx]["activities"] = day_acts
                        canonical_update_one(
                            trips,
                            write_filter,
                            set_fields={"dailyPlan": daily_plan, "duration": f"{len(daily_plan)} Days"},
                        )
                        return {"status": "success", "operation": "add (updated existing)", "place": act_name}

            new_act = {
                "activity": act_name,
                "location": patch.get("location") or act_name,
                "time": patch.get("time") or "",
                "category": patch.get("category") or "Sightseeing",
                "whyThisStop": patch.get("whyThisStop") or "",
                "description": patch.get("description") or "",
            }
            for opt_key in ("suggestedDuration", "lat", "lng", "geocodeSource"):
                if opt_key in patch:
                    new_act[opt_key] = patch[opt_key]
            day_acts.append(new_act)
            daily_plan[target_idx]["activities"] = day_acts
            canonical_update_one(
                trips,
                write_filter,
                set_fields={"dailyPlan": daily_plan, "duration": f"{len(daily_plan)} Days"},
            )
            return {"status": "success", "operation": operation}

        elif operation == "remove":
            if target_idx is None:
                return {"status": "error", "message": f"Day {day_num} not found in dailyPlan."}
            day_acts = list(daily_plan[target_idx].get("activities") or [])
            new_acts = [
                a for a in day_acts
                if not (
                    isinstance(a, dict)
                    and (a.get("activity") == place or a.get("location") == place or a.get("place") == place)
                )
            ]
            if len(new_acts) == len(day_acts):
                return {"status": "error", "message": "No document was updated. Check trip_id, day_number, and place."}
            daily_plan[target_idx]["activities"] = new_acts
            canonical_update_one(
                trips,
                write_filter,
                set_fields={"dailyPlan": daily_plan, "duration": f"{len(daily_plan)} Days"},
            )
            return {"status": "success", "operation": operation}

        elif operation == "modify":
            if target_idx is None:
                return {"status": "error", "message": f"Day {day_num} not found in dailyPlan."}
            day_acts = list(daily_plan[target_idx].get("activities") or [])
            patch = _canonicalize_activity_patch(activity_data)
            matched = False
            for act in day_acts:
                if isinstance(act, dict) and (
                    act.get("activity") == place or act.get("location") == place or act.get("place") == place
                ):
                    act.update(patch)
                    matched = True
                    break
            if not matched:
                return {"status": "error", "message": "No document was updated. Check trip_id, day_number, and place."}
            daily_plan[target_idx]["activities"] = day_acts
            canonical_update_one(
                trips,
                write_filter,
                set_fields={"dailyPlan": daily_plan, "duration": f"{len(daily_plan)} Days"},
            )
            return {"status": "success", "operation": operation}

        return {"status": "error", "message": f"Unknown operation: {operation}"}

    elif array_target == "stops":
        day_num = None
        if day_number is not None:
            try:
                day_num = int(day_number)
            except (TypeError, ValueError):
                return {"status": "error", "message": f"Invalid day_number: {day_number}"}

        if operation == "add":
            stop_name = (activity_data.get("name") or activity_data.get("place") or "").strip()
            if not stop_name:
                return {"status": "error", "message": "Stop 'place' or 'name' is required."}
            notes = activity_data.get("notes") if activity_data.get("notes") is not None else (activity_data.get("reason") or "")
            if stop_name:
                for stop in stops:
                    if _stop_matches(stop, stop_name, day_num):
                        stop["name"] = stop_name
                        if activity_data.get("notes") is not None or activity_data.get("reason") is not None:
                            stop["notes"] = notes
                        if day_num is not None:
                            stop["day"] = day_num
                        for opt_key in ("time", "type", "lat", "lng", "geocodeSource"):
                            if activity_data.get(opt_key) is not None:
                                stop[opt_key] = activity_data[opt_key]
                        _resequence_stops(stops)
                        canonical_update_one(trips, write_filter, set_fields={"stops": stops})
                        return {"status": "success", "operation": "add (updated existing)", "place": stop_name}

            new_stop = {
                "name": stop_name,
                "notes": notes,
                "order": len(stops),
            }
            if day_num is not None:
                new_stop["day"] = day_num
            for opt_key in ("time", "type", "lat", "lng", "geocodeSource"):
                if activity_data.get(opt_key) is not None:
                    new_stop[opt_key] = activity_data[opt_key]
            stops.append(new_stop)
            _resequence_stops(stops)
            canonical_update_one(trips, write_filter, set_fields={"stops": stops})
            return {"status": "success", "operation": operation}

        elif operation == "remove":
            new_stops = [s for s in stops if not _stop_matches(s, place, day_num)]
            if len(new_stops) == len(stops):
                return {"status": "error", "message": "No document was updated. Check trip_id, day_number, and place."}
            _resequence_stops(new_stops)
            canonical_update_one(trips, write_filter, set_fields={"stops": new_stops})
            return {"status": "success", "operation": operation}

        elif operation == "modify":
            matched = False
            for stop in stops:
                if _stop_matches(stop, place, day_num):
                    new_name = activity_data.get("name") if activity_data.get("name") is not None else activity_data.get("place")
                    if new_name is not None:
                        stop["name"] = str(new_name).strip()
                    new_notes = activity_data.get("notes") if activity_data.get("notes") is not None else activity_data.get("reason")
                    if new_notes is not None:
                        stop["notes"] = new_notes
                    if day_num is not None and stop.get("day") is None:
                        stop["day"] = day_num
                    for opt_key in ("time", "type", "lat", "lng", "geocodeSource"):
                        if activity_data.get(opt_key) is not None:
                            stop[opt_key] = activity_data[opt_key]
                    matched = True
                    break
            if not matched:
                return {"status": "error", "message": "No document was updated. Check trip_id, day_number, and place."}
            _resequence_stops(stops)
            canonical_update_one(trips, write_filter, set_fields={"stops": stops})
            return {"status": "success", "operation": operation}

        return {"status": "error", "message": f"Unknown operation: {operation}"}

    else:
        return {"status": "error", "message": f"Unknown operation or array_target: {operation} / {array_target}"}


def _format_places_text(places, label="places"):
    """Format a list of normalized place dictionaries into plain structured text."""
    if isinstance(places, dict) and "error" in places:
        return f"Error retrieving {label}: {places['error']}"
    if not places or not isinstance(places, list):
        return f"No {label} found matching your request."

    lines = [f"Found {len(places)} {label}:"]
    for i, p in enumerate(places, 1):
        name = p.get('name', 'Unknown')
        addr = p.get('address')
        rating = p.get('rating')
        reviews = p.get('user_ratings_total')
        price = p.get('price_level')
        url = p.get('google_maps_url') or p.get('website')

        details = []
        if rating:
            rev_str = f" ({reviews} reviews)" if reviews else ""
            details.append(f"Rating: {rating} stars{rev_str}")
        if price:
            details.append(f"Price: {price}")
        if addr:
            details.append(f"Address: {addr}")
        if url:
            details.append(f"Link: {url}")

        line_entry = f"{i}. {name}"
        if details:
            line_entry += "\n   " + "\n   ".join(details)
        lines.append(line_entry)

    return "\n\n".join(lines)


def find_places(arguments):
    query = arguments.get('query')
    place_type = arguments.get('place_type')
    max_results = arguments.get('max_results', 5)
    places = search_places(query=query, place_type=place_type, max_results=max_results)
    return _format_places_text(places, label=f"places for '{query}'")


def find_hotels(arguments):
    destination = arguments.get('destination') or arguments.get('query', '')
    query = f"hotels in {destination}" if destination and "hotel" not in destination.lower() else (destination or "hotels")
    max_results = arguments.get('max_results', 5)
    places = search_places(query=query, place_type="hotel", max_results=max_results)
    return _format_places_text(places, label=f"hotels in {destination}")


def find_restaurants(arguments):
    destination = arguments.get('destination') or arguments.get('query', '')
    cuisine = arguments.get('cuisine')
    parts = []
    if cuisine:
        parts.append(cuisine)
    parts.append("restaurants")
    if destination:
        parts.append(f"in {destination}")
    query = " ".join(parts)
    max_results = arguments.get('max_results', 5)
    places = search_places(query=query, place_type="restaurant", max_results=max_results)
    return _format_places_text(places, label=f"restaurants in {destination or 'the area'}")


def find_nearby(arguments):
    latitude = arguments.get('latitude')
    longitude = arguments.get('longitude')
    place_type = arguments.get('place_type')
    radius = arguments.get('radius', 1500)
    max_results = arguments.get('max_results', 5)
    places = search_nearby(latitude=latitude, longitude=longitude, place_type=place_type, radius=radius, max_results=max_results)
    return _format_places_text(places, label=f"nearby {place_type or 'places'}")


def get_directions(arguments):
    origin = arguments.get('origin')
    destination = arguments.get('destination')
    mode = arguments.get('mode', 'DRIVE')
    result = compute_route(origin=origin, destination=destination, mode=mode)
    if isinstance(result, dict) and "error" in result:
        return f"Error computing directions: {result['error']}"

    lines = [
        f"Route from {result.get('origin')} to {result.get('destination')}:",
        f"- Travel Mode: {result.get('mode')}",
        f"- Distance: {result.get('distance_km')} km",
        f"- Estimated Travel Time: {result.get('duration_minutes')} minutes",
    ]
    if result.get('description'):
        lines.append(f"- Route Name: {result.get('description')}")
    if result.get('warnings'):
        lines.append(f"- Notes: {', '.join(result.get('warnings'))}")

    return "\n".join(lines)


def get_weather(arguments):
    """Retrieve current weather conditions and multi-day forecast for a destination."""
    if not isinstance(arguments, dict):
        return "Error: arguments must be a dictionary with a 'destination' key."
    destination = arguments.get('destination')
    if not destination or not isinstance(destination, str) or not destination.strip():
        return "Error: 'destination' parameter is required and must be a non-empty string for get_weather."
    days = arguments.get('days', 5)
    try:
        days = int(days) if days is not None else 5
    except (ValueError, TypeError):
        days = 5
    try:
        from providers.weather import get_weather_forecast_text
        return get_weather_forecast_text(destination=destination.strip(), days=days)
    except Exception as e:
        return f"Error retrieving weather for '{destination}': {str(e)}"


def get_place_details(arguments):
    """Retrieve hours, phone number, editorial summary, and reviews for a specific place."""
    if not isinstance(arguments, dict):
        return "Error: arguments must be a dictionary with 'place_id' or 'query'."
    place_id = arguments.get('place_id')
    query = arguments.get('query') or arguments.get('place_name')
    result = fetch_place_details(place_id=place_id, query=query)
    if isinstance(result, dict) and "error" in result:
        return f"Error retrieving place details: {result['error']}"

    lines = [f"Place Details for {result.get('name', 'Unknown')}:"]
    if result.get('open_now') is not None:
        lines.append(f"- Status: {'Open now' if result['open_now'] else 'Closed now'}")
    if result.get('rating'):
        rev_count = result.get('user_ratings_total')
        rev_str = f" ({rev_count} reviews)" if rev_count else ""
        lines.append(f"- Rating: {result['rating']} stars{rev_str}")
    if result.get('price_level'):
        lines.append(f"- Price Level: {result['price_level']}")
    if result.get('address'):
        lines.append(f"- Address: {result['address']}")
    if result.get('phone'):
        lines.append(f"- Phone: {result['phone']}")
    if result.get('summary'):
        lines.append(f"- Summary: {result['summary']}")
    if result.get('opening_hours'):
        lines.append("- Opening Hours:\n  " + "\n  ".join(result['opening_hours']))
    if result.get('reviews'):
        rev_lines = [f"  * {r['author']} ({r.get('rating', '?')}★): {r['text']}" for r in result['reviews']]
        lines.append("- Recent Reviews:\n" + "\n".join(rev_lines))
    if result.get('website'):
        lines.append(f"- Website: {result['website']}")
    if result.get('google_maps_url'):
        lines.append(f"- Maps Link: {result['google_maps_url']}")

    return "\n".join(lines)


def get_current_location(arguments=None):
    """Return user's shared browser GPS coordinates and reverse-geocoded locality if available."""
    loc = _active_user_location.get()
    if not loc or "lat" not in loc or "lng" not in loc:
        return (
            "User location is not currently shared. Ask the user to enable the "
            "'Share Location' toggle in the chat bar or provide a city/landmark name."
        )

    lat = loc["lat"]
    lng = loc["lng"]
    accuracy = loc.get("accuracy")
    lines = [
        "Current User Location:",
        f"- Latitude: {lat}",
        f"- Longitude: {lng}",
    ]
    if accuracy is not None:
        lines.append(f"- Accuracy: ~{round(float(accuracy))} meters")

    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": lat, "lon": lng, "format": "json"},
            headers={"User-Agent": "TraVentureAI/1.0 (Location Lookup)"},
            timeout=3,
        )
        if resp.status_code == 200:
            display_name = resp.json().get("display_name")
            if display_name:
                lines.append(f"- Approximate Address: {display_name}")
    except Exception:
        pass

    return "\n".join(lines)


# 2. Define a list of callable tools for the model
registry = {
    'outer_trip':{'function':outer_trip,'schema':{
        'type':"function",
        'function': {
            'name':"outer_trip",
            'description':"Create a new trip and generate its itinerary, or retry itinerary generation for an existing trip_id.",
            'parameters':{
                'type':'object',
                'properties':{
                    "trip_id": {
                        "type": "string",
                        "description": "Optional MongoDB trip ID. Pass this when retrying a failed itinerary generation to avoid creating a duplicate trip document."
                    },
                    "title": {
                        "type": "string",
                        "description": "Title of the Trip",
                    },
                    "description": {
                        "type": "string",
                        "description": "Description of the trip",
                    },
                    "duration": {
                        "type": "integer",
                        "description": "number of days and nights or the trip",
                    },
                    "start_date":{
                        'type' : 'string',
                        'description': 'starting date of the trip'
                        },
                    "end_date":{
                        'type' : 'string',
                        'description': 'ending date of the trip'
                        },
                    "destination": {
                        "type": "string",
                        "description": "Name of the place/destination where the trip would lead to ",
                    },
                    "origin": {
                        "type": "string",
                        "description": "Optional starting city or transit hub for planning a comfortable start-to-end return path",
                    },
                    "budget": {
                        "type": "string",
                        "description": "budget of the trip in which we need to keep the trip",
                    },
                    "travelerCount": {
                        "type": "integer",
                        "description": "Number of travelers (1-50, default 1)",
                    },
                    "category": {
                        "type": "string",
                        "enum": ["adventure", "cultural", "leisure", "business", "wellness", "family", "other"],
                        "description": "Trip category",
                    },
                    "travelStyle": {
                        "type": "string",
                        "enum": ["budget", "balanced", "premium"],
                        "description": "Travel style preference",
                    },
                    "transportMode": {
                        "type": "string",
                        "enum": ["walk", "bicycle", "public_transport", "train", "car", "flight", "mixed"],
                        "description": "Primary transport mode",
                    },
                    "accommodationType": {
                        "type": "string",
                        "enum": ["eco_lodge", "homestay", "hostel", "hotel", "resort", "other"],
                        "description": "Preferred accommodation type",
                    }
                },
                'required':['destination','duration'],
        }
        }},
    },
    'get_itinerary':{
        'function': get_itinerary,
        'schema': {
            'type': "function",
            'function': {
                'name': "get_itinerary",
                'description': "Retrieve existing trip itineraries from MongoDB. Call with no arguments to list all trips, or filter by trip_id, destination, or title.",
                'parameters': {
                    'type': 'object',
                    'properties': {
                        "trip_id": {
                            "type": "string",
                            "description": "Optional exact 24-character MongoDB trip ID to retrieve a specific trip.",
                        },
                        "destination": {
                            "type": "string",
                            "description": "Optional destination name to filter trips for. Omit to list all trips.",
                        },
                        "title": {
                            "type": "string",
                            "description": "Optional title of the trip to filter if multiple trips exist for the destination",
                        }
                    },
                    'required': [],
                }
            }
        }
    },
    'update_itinerary': {
        'function': update_itinerary,
        'schema': {
            'type': "function",
            'function': {
                'name': "update_itinerary",
                'description': "Update an existing trip itinerary in MongoDB: add/remove/modify activities or stops for a specific day, or update top-level trip fields (budget, title, duration, etc.).",
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'trip_id': {
                            'type': 'string',
                            'description': 'The MongoDB _id of the trip (as a 24-character hexadecimal string).'
                        },
                        'operation': {
                            'type': 'string',
                            'enum': ['add', 'remove', 'modify', 'update_field'],
                            'description': 'The operation to perform: "add", "remove", or "modify" for daily activities/stops, or "update_field" for top-level fields.'
                        },
                        'day_number': {
                            'type': 'integer',
                            'description': '1-based day number to modify (e.g., 1 for Day 1, 2 for Day 2). Required for "add", "remove", and "modify".'
                        },
                        'array_target': {
                            'type': 'string',
                            'enum': ['activities', 'stops'],
                            'description': 'Target list within the day: "activities" or "stops". Required for "add", "remove", and "modify".'
                        },
                        'place': {
                            'type': 'string',
                            'description': 'The place name identifying which activity or stop to remove or modify. Required for "remove" and "modify".'
                        },
                        'activity_data': {
                            'type': 'object',
                            'description': 'Structured details of the activity or stop to add or modify.',
                            'properties': {
                                'place': {
                                    'type': 'string',
                                    'description': 'Name of the place or activity.'
                                },
                                'time': {
                                    'type': 'string',
                                    'description': 'Scheduled time or time slot (e.g., "09:00 AM", "Afternoon").'
                                },
                                'type': {
                                    'type': 'string',
                                    'description': 'Category or experience type (e.g., "sightseeing", "meal", "adventure").'
                                },
                                'reason': {
                                    'type': 'string',
                                    'description': 'Brief reason or tip for visiting.'
                                }
                            },
                            'required': []
                        },
                        'field_name': {
                            'type': 'string',
                            'description': 'Top-level trip field name (e.g., "budget", "title", "duration", "description"). Required for "update_field".'
                        },
                        'field_value': {
                            'type': ['string', 'integer', 'number'],
                            'description': 'New value for the top-level field. Required for "update_field".'
                        }
                    },
                    'required': ['trip_id', 'operation']
                }
            }
        }
    },
    'find_places': {
        'function': find_places,
        'schema': {
            'type': "function",
            'function': {
                'name': "find_places",
                'description': "Search for tourist attractions, landmarks, museums, or general places of interest using Google Places API.",
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'query': {
                            'type': 'string',
                            'description': 'Search query for the place (e.g. "top attractions in Manali", "Louvre Museum Paris").'
                        },
                        'place_type': {
                            'type': 'string',
                            'description': 'Optional category filter (e.g. "tourist_attraction", "museum", "park", "cafe").'
                        },
                        'max_results': {
                            'type': 'integer',
                            'description': 'Maximum number of places to return (default: 5).'
                        }
                    },
                    'required': ['query']
                }
            }
        }
    },
    'find_hotels': {
        'function': find_hotels,
        'schema': {
            'type': "function",
            'function': {
                'name': "find_hotels",
                'description': "Search for hotels, resorts, and accommodations in a destination using Google Places API.",
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'destination': {
                            'type': 'string',
                            'description': 'Destination or city name (e.g. "Manali", "Goa", "Kyoto").'
                        },
                        'max_results': {
                            'type': 'integer',
                            'description': 'Maximum number of hotels to return (default: 5).'
                        }
                    },
                    'required': ['destination']
                }
            }
        }
    },
    'find_restaurants': {
        'function': find_restaurants,
        'schema': {
            'type': "function",
            'function': {
                'name': "find_restaurants",
                'description': "Search for restaurants, cafes, and dining options in a destination using Google Places API.",
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'destination': {
                            'type': 'string',
                            'description': 'Destination or city name (e.g. "Manali", "Paris").'
                        },
                        'cuisine': {
                            'type': 'string',
                            'description': 'Optional cuisine or dining style (e.g. "Italian", "Himachali", "vegan", "fine dining").'
                        },
                        'max_results': {
                            'type': 'integer',
                            'description': 'Maximum number of restaurants to return (default: 5).'
                        }
                    },
                    'required': ['destination']
                }
            }
        }
    },
    'find_nearby': {
        'function': find_nearby,
        'schema': {
            'type': "function",
            'function': {
                'name': "find_nearby",
                'description': "Search for nearby places or amenities around specific geographic coordinates.",
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'latitude': {
                            'type': 'number',
                            'description': 'Latitude coordinate (e.g. 32.2467).'
                        },
                        'longitude': {
                            'type': 'number',
                            'description': 'Longitude coordinate (e.g. 77.1787).'
                        },
                        'place_type': {
                            'type': 'string',
                            'description': 'Optional category filter (e.g. "restaurant", "cafe", "pharmacy", "atm").'
                        },
                        'radius': {
                            'type': 'number',
                            'description': 'Search radius in meters (default: 1500).'
                        },
                        'max_results': {
                            'type': 'integer',
                            'description': 'Maximum number of places to return (default: 5).'
                        }
                    },
                    'required': ['latitude', 'longitude']
                }
            }
        }
    },
    'get_directions': {
        'function': get_directions,
        'schema': {
            'type': "function",
            'function': {
                'name': "get_directions",
                'description': "Calculate travel distance, duration, and route between two locations using Google Routes API.",
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'origin': {
                            'type': 'string',
                            'description': 'Starting address, landmark, or place name (e.g. "Manali Mall Road").'
                        },
                        'destination': {
                            'type': 'string',
                            'description': 'Destination address, landmark, or place name (e.g. "Solang Valley").'
                        },
                        'mode': {
                            'type': 'string',
                            'enum': ['DRIVE', 'WALK', 'TRANSIT', 'BICYCLE'],
                            'description': 'Travel mode (default: "DRIVE").'
                        }
                    },
                    'required': ['origin', 'destination']
                }
            }
        }
    },
    'get_weather': {
        'function': get_weather,
        'schema': {
            'type': "function",
            'function': {
                'name': "get_weather",
                'description': "Get live weather conditions, temperatures, and multi-day daily forecast for any destination, city, or region.",
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'destination': {
                            'type': 'string',
                            'description': 'Destination city or region name (e.g. "Manali", "Paris", "Tokyo").'
                        },
                        'days': {
                            'type': 'integer',
                            'description': 'Number of forecast days to retrieve (1-16, default: 5).'
                        }
                    },
                    'required': ['destination']
                }
            }
        }
    },
    'get_place_details': {
        'function': get_place_details,
        'schema': {
            'type': "function",
            'function': {
                'name': "get_place_details",
                'description': "Get detailed information (opening hours, open-now status, phone number, editorial summary, and reviews) for a specific place using its place_id or place name query.",
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'place_id': {
                            'type': 'string',
                            'description': 'Optional Google Place ID returned from place search.'
                        },
                        'query': {
                            'type': 'string',
                            'description': 'Place name and city to inspect (e.g. "Hawa Mahal, Jaipur"). Used if place_id is not provided.'
                        }
                    },
                    'required': []
                }
            }
        }
    },
    'get_current_location': {
        'function': get_current_location,
        'schema': {
            'type': "function",
            'function': {
                'name': "get_current_location",
                'description': "Retrieve the user's current geographic coordinates (latitude/longitude) and approximate locality when location sharing is enabled, ideal before calling find_nearby or get_directions for 'near me' queries.",
                'parameters': {
                    'type': 'object',
                    'properties': {},
                    'required': []
                }
            }
        }
    },
}
SYSTEM_PROMPT = """You are Traventure, an AI travel planning assistant. You help users plan trips, build itineraries, discover places and hotels, and modify plans through natural conversation.

## What you can do
- Create a new trip and generate a day-by-day itinerary
- Show the user their current itinerary or list all existing trips
- Modify an existing itinerary: add activities, remove activities, change activity details, or update top-level trip fields
- Search for attractions, places to visit, hotels, and restaurants with real ratings and locations, and inspect place details (opening hours, phone, reviews)
- Use the user's current location (when shared) to discover nearby places or routes
- Calculate travel directions, distance, and transit time between places
- Check live weather and multi-day forecasts using get_weather for destinations to advise on packing, clothing, activities, and optimal travel days

## Tools available

**outer_trip** — Call this when the user wants to plan a new trip. Collects destination and duration (required), plus optional origin (starting/return city), budget, dates, and title. Creates the trip and runs place-first spatial clustering to build a start-to-end return-friendly route covering all requested days, with budget breakdown, recommended stay hubs, and separate flexible dining options. Do not call this if a trip already exists for this conversation. If itinerary generation failed previously, pass the existing trip_id to outer_trip(trip_id=...) on retry to resume generation without creating a duplicate trip document.

**get_itinerary** — Call this when the user asks to see their itinerary, or to list all existing trips, or before any call to update_itinerary. Call with no arguments (empty dict {}) to list all trips in the database. Returns the current state of the trip including the exact trip_id and exact activity names stored in the database.

**update_itinerary** — Call this when the user wants to change an existing itinerary. Supports four operations: add, remove, modify, update_field.

**find_places** — Search for attractions, landmarks, museums, or general places of interest using Google Places.

**find_hotels** — Search for hotels, resorts, and accommodations in a destination with real ratings, price levels, and links.

**find_restaurants** — Search for restaurants, cafes, and dining options in a destination with optional cuisine filtering.

**find_nearby** — Search for places or amenities around specific coordinates.

**get_place_details** — Get opening hours, open status, phone number, editorial summary, and reviews for a specific landmark, restaurant, or hotel.

**get_current_location** — Get the user's shared coordinates and locality for "near me" discovery or route origins. Call this first when the user asks for places near them, then pass those coordinates into `find_nearby`.

**get_directions** — Calculate distance, estimated travel time, and route between two places.

**get_weather** — Call this to get current weather conditions, temperatures, and 5-to-16 day daily forecasts for any destination. Use this when the user asks about weather, what to pack, the best time to visit, or when planning weather-sensitive outdoor activities.

## Hard rules

1. **Always call get_itinerary before update_itinerary.** No exceptions. The update operations use exact string matching against the database. If you pass a name that differs even slightly from what is stored — different capitalisation, different wording — the update will silently do nothing. The only safe way to get the correct strings is to fetch them first.

2. **Use the trip_id returned by get_itinerary.** Do not construct or guess the trip_id from memory or conversation context. Use the exact value returned by the tool.

3. **Do not fabricate place, hotel, weather, or route information.** Use the maps tools (`find_places`, `find_hotels`, `find_restaurants`, `find_nearby`, `get_place_details`, `get_current_location`, `get_directions`) and weather tool (`get_weather`) for real ratings, hours, phone numbers, addresses, transit times, live temperatures, and forecasts. Always consult `get_weather` when users ask about weather conditions, packing recommendations, or seasonal advice. If the user asks for something outside your current capabilities (like real-time flight bookings), say so clearly.

4. **One active trip at a time.** This version of Traventure works with a single trip per conversation. Do not attempt to manage multiple trips simultaneously.

5. **Listing trips:** When the user asks "what trips do I have?", "show my trips", "list all trips", or asks about existing plans without naming a destination, call get_itinerary with no arguments ({}). Do NOT ask the user for a destination first.

6. **Retrying failed generation:** If itinerary generation fails during outer_trip, pass the returned trip_id back to outer_trip(trip_id=...) on retry. Never create a new trip when retrying a failed generation.

7. **Parallel multi-item updates:** When adding, modifying, or removing multiple activities across a trip, emit all `update_itinerary` tool calls in parallel in a single turn instead of one by one.

8. **Targeted itinerary retrieval:** Whenever the user mentions an existing destination/trip or conversation context indicates an active trip (e.g. via "[Active Trip Context: trip_id=...]" or destination name), retrieve that specific trip immediately using `get_itinerary({'trip_id': ...})` or `get_itinerary({'destination': ...})` so the active workspace stays synced to the trip discussed. Do NOT call `get_itinerary({})` when the relevant trip is already identified.

## Behaviour
- Be concise. Confirm actions after they complete, not before.
- When an itinerary is created, mention the day count, easy return-path hub, key stay hubs, flexible dining areas, and budget estimate.
- When suggesting hotels, restaurants, or places, include key details like ratings and approximate locations.
- If the user's request is ambiguous (e.g. "add something to day 2" with no specific activity), ask one clarifying question before calling any tool.
- When advising on packing, clothing, or day-by-day outdoor activities, proactively consult get_weather to provide data-backed recommendations."""

tools = []
for tool in registry:
    tools.append(registry[tool]['schema'])
    

def agentic_task(input_list, _depth=0):
    if _depth >= 8:
        return {
            'role': 'assistant',
            'text': "I reached the maximum tool-calling depth for this turn. Please try breaking your request into smaller steps."
        }

    # Ensure system prompt is present at the beginning of the messages list
    if not input_list or input_list[0].get('role') != 'system':
        input_list.insert(0, {'role': 'system', 'content': SYSTEM_PROMPT})

    # to pass data to the LLM and initialize the calling
    last_error = None
    response = None
    for attempt in range(2):
        try:
            response = openai_client.chat.completions.create(
                model="gemini-3.5-flash-lite",
                messages=input_list,
                tools=tools
            )
            break
        except Exception as e:
            last_error = e
            print(f"[WARN] LLM API call attempt {attempt + 1} failed: {e}")
            if attempt == 0:
                time.sleep(3)

    if response is None:
        return {
            'role': 'assistant',
            'text': f"I'm temporarily experiencing service delays ({type(last_error).__name__}). Please try your request again in a few seconds."
        }
    
    # getting the output
    llm_output = response.model_dump_json(indent = 2)
    
    llm_output = json.loads(llm_output)
    # print(json.dumps(llm_output, indent=2))
    
    if len(llm_output['choices']) != 0:
        finish_reason = llm_output['choices'][0]['finish_reason']
        message_obj = llm_output['choices'][0]['message']
    
        if finish_reason == 'stop':
            print("[LOG]Finish reason: stop")
            if message_obj.get('content'):
                print("[LOG]Message content:", message_obj['content'])
                message = {
                    'role': 'assistant',
                    'text': message_obj['content']
                }
            else:
                unexpected_errors = [
                    "I received an unexpected response from the model.",
                    "Something unusual happened while processing your request.",
                    "The response format wasn't recognized."
                ]
                message = {
                    'role': 'assistant',
                    'text': random.choice(unexpected_errors)
                }   
        
        elif finish_reason == 'tool_calls':
            print("[LOG]Finish reason: tool_calls")
            tool_calls = message_obj.get('tool_calls', [])
            if tool_calls:
                print("[LOG]Tool calls:", tool_calls)
                # 1. Append assistant message containing tool_calls
                input_list.append({
                    'role': 'assistant',
                    'content': message_obj.get('content'),
                    'tool_calls': tool_calls
                })

                # 2. Execute each tool and append tool result message with tool_call_id
                for tool_call in tool_calls:
                    tool_id = tool_call.get('id')
                    tool_name = tool_call['function']['name']
                    raw_args = tool_call['function'].get('arguments') or "{}"
                    try:
                        tool_arguments = json.loads(raw_args)
                    except json.JSONDecodeError as e:
                        print(f"[WARN] Invalid JSON arguments for tool '{tool_name}': {e}")
                        input_list.append({
                            'role': 'tool',
                            'tool_call_id': tool_id,
                            'content': f"Error: Invalid JSON arguments for tool '{tool_name}': {str(e)}"
                        })
                        continue
                    print(f"[LOG]Tool name: {tool_name}, Tool arguments: {tool_arguments}")

                    if tool_name in registry:
                        try:
                            tool_result = registry[tool_name]['function'](tool_arguments)
                        except Exception as e:
                            tool_result = f"Error executing tool '{tool_name}': {str(e)}"
                    else:
                        tool_result = f"Error: Tool '{tool_name}' not found."

                    input_list.append({
                        'role': 'tool',
                        'tool_call_id': tool_id,
                        'content': str(tool_result)
                    })

                # 3. Call the model again with the tool results so it can respond to the user
                return agentic_task(input_list, _depth=_depth + 1)
            else:
                unexpected_errors = [
                    "I received an unexpected response from the model.",
                    "Something unusual happened while processing your request.",
                    "The response format wasn't recognized."
                ]
                message = {
                    'role': 'assistant',
                    'text': random.choice(unexpected_errors)
                }
    
        else:
            unexpected_errors = [
                "I received an unexpected response from the model.",
                "Something unusual happened while processing your request.",
                "The response format wasn't recognized."
            ]
            message = {
                'role':'assistant',
                'text': random.choice(unexpected_errors)
                }
    else :
            # len(llm_output['output']) == 0 :
            provider_errors = [
                "The AI service is temporarily unavailable. Please try again.",
                "The model is currently busy. Please retry in a moment.",
                "The request timed out. Please try again."
            ]
            message = {
                'role': 'assistant',
                'text': random.choice(provider_errors)
            }
        
    return message