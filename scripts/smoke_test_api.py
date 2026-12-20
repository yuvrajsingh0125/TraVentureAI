#!/usr/bin/env python3
"""
Comprehensive Smoke Test Suite for TraVentureAI FastAPI Backend.
Verifies all 8 tools and integration boundaries over HTTP with strict latency thresholds.
"""

from datetime import datetime, timedelta, timezone
import os
import sys
import time
from bson import ObjectId
import jwt
import requests

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import config  # noqa: E402

BASE_URL = "http://127.0.0.1:8000"
CHAT_URL = f"{BASE_URL}/api/chat"
TRIPS_URL = f"{BASE_URL}/api/trips"

# Latency ceilings (seconds)
TIMEOUT_GROUP_1 = 15.0  # Maps & Discovery (Stateless)
TIMEOUT_GROUP_2 = 15.0  # Database Retrieval
TIMEOUT_GROUP_3 = 30.0  # Conversational Modification (Multi-turn / Chained tools)
TIMEOUT_GROUP_4 = 45.0  # Trip Creation & Plan Generation


def build_auth_headers() -> dict:
    """Build authenticated headers from INTERNAL_SERVICE_SECRET or JWT_SECRET."""
    user_id = os.getenv("SMOKE_TEST_USER_ID") or str(ObjectId())
    if not ObjectId.is_valid(user_id):
        print(f"[FAIL] Invalid SMOKE_TEST_USER_ID '{user_id}'; must be a 24-hex ObjectId.")
        sys.exit(1)

    if config.INTERNAL_SERVICE_SECRET:
        return {
            "X-Internal-Secret": config.INTERNAL_SERVICE_SECRET,
            "X-User-Id": user_id,
            "X-User-Role": "trip-manager",
        }

    if config.JWT_SECRET:
        token = jwt.encode(
            {
                "id": user_id,
                "role": "trip-manager",
                "exp": datetime.now(timezone.utc) + timedelta(hours=1),
            },
            config.JWT_SECRET,
            algorithm="HS256",
        )
        return {"Authorization": f"Bearer {token}"}

    print("[FAIL] Neither INTERNAL_SERVICE_SECRET nor JWT_SECRET is configured in environment/.env.")
    sys.exit(1)


def post_chat(prompt: str, timeout: float, headers: dict):
    start = time.time()
    payload = {"messages": [{"role": "user", "content": prompt}]}
    try:
        res = requests.post(CHAT_URL, json=payload, headers=headers, timeout=timeout)
        duration = time.time() - start
        return res.status_code, res.json() if res.status_code == 200 else res.text, duration
    except requests.exceptions.Timeout:
        return 408, {"error": f"Request timed out after {timeout}s"}, time.time() - start
    except Exception as e:
        return 500, {"error": str(e)}, time.time() - start


def main():
    print("=" * 80)
    print("TRAVENTURE AI — FASTAPI INTEGRATION & BOUNDARY SMOKE TEST")
    print("=" * 80)

    auth_headers = build_auth_headers()

    # 0. Health Check
    try:
        health_res = requests.get(f"{BASE_URL}/health", timeout=3.0)
        if health_res.status_code != 200:
            print(f"[FAIL] Backend is not healthy: HTTP {health_res.status_code}")
            sys.exit(1)
        print("[PASS] Backend health check: OK\n")
    except Exception as e:
        print(f"[FAIL] Could not connect to {BASE_URL}: {e}")
        print("Please start Uvicorn first: uvicorn backend.main:app --port 8000")
        sys.exit(1)

    results = []
    created_trip_id = None

    # Helper for recording results
    def record(test_name, group, passed, duration, threshold, notes=""):
        status = "PASS" if passed else "FAIL"
        results.append({
            "name": test_name,
            "group": group,
            "status": status,
            "duration": round(duration, 2),
            "threshold": threshold,
            "notes": notes
        })
        print(f"[{status}] {test_name} ({round(duration, 2)}s / max {threshold}s)")
        if not passed and notes:
            print(f"       Details: {notes}")

    # =========================================================================
    # GROUP 1: MAPS & DISCOVERY TOOLS (Threshold: 15s)
    # =========================================================================
    print("--- GROUP 1: Maps & Discovery Tools (Threshold: 15s) ---")

    # Test 1: find_hotels
    time.sleep(2)
    status, body, duration = post_chat("Find me 2 good hotels in Jaipur", TIMEOUT_GROUP_1, auth_headers)
    passed = status == 200 and duration <= TIMEOUT_GROUP_1 and "hotel" in str(body).lower()
    record("Test 1: find_hotels", "Group 1", passed, duration, TIMEOUT_GROUP_1,
           f"HTTP {status}" if status != 200 else ("Exceeded timeout" if duration > TIMEOUT_GROUP_1 else ""))

    # Test 2: find_places
    time.sleep(2)
    status, body, duration = post_chat("What are top tourist attractions in Jaipur?", TIMEOUT_GROUP_1, auth_headers)
    passed = status == 200 and duration <= TIMEOUT_GROUP_1 and len(str(body.get("content", ""))) > 50
    record("Test 2: find_places", "Group 1", passed, duration, TIMEOUT_GROUP_1,
           f"HTTP {status}" if status != 200 else ("Exceeded timeout" if duration > TIMEOUT_GROUP_1 else ""))

    # Test 3: find_restaurants
    time.sleep(2)
    status, body, duration = post_chat("Recommend vegetarian restaurants in Jaipur", TIMEOUT_GROUP_1, auth_headers)
    passed = status == 200 and duration <= TIMEOUT_GROUP_1 and len(str(body.get("content", ""))) > 50
    record("Test 3: find_restaurants", "Group 1", passed, duration, TIMEOUT_GROUP_1,
           f"HTTP {status}" if status != 200 else ("Exceeded timeout" if duration > TIMEOUT_GROUP_1 else ""))

    # Test 4: find_nearby (coordinates serialization)
    time.sleep(2)
    status, body, duration = post_chat("Find cafes near latitude 26.9124 and longitude 75.7873", TIMEOUT_GROUP_1, auth_headers)
    passed = status == 200 and duration <= TIMEOUT_GROUP_1 and len(str(body.get("content", ""))) > 30
    record("Test 4: find_nearby (float coords)", "Group 1", passed, duration, TIMEOUT_GROUP_1,
           f"HTTP {status}" if status != 200 else ("Exceeded timeout" if duration > TIMEOUT_GROUP_1 else ""))

    # Test 5: get_directions
    time.sleep(2)
    status, body, duration = post_chat("How far is Amber Fort from Hawa Mahal in Jaipur by car?", TIMEOUT_GROUP_1, auth_headers)
    content = str(body.get("content", "")).lower()
    passed = status == 200 and duration <= TIMEOUT_GROUP_1 and ("km" in content or "minute" in content or "drive" in content)
    record("Test 5: get_directions", "Group 1", passed, duration, TIMEOUT_GROUP_1,
           f"HTTP {status}" if status != 200 else ("Exceeded timeout" if duration > TIMEOUT_GROUP_1 else ""))

    # =========================================================================
    # GROUP 2: TARGETED RETRIEVAL (Threshold: 15s)
    # =========================================================================
    print("\n--- GROUP 2: Targeted Retrieval (Threshold: 15s) ---")

    # Test 6: get_itinerary (targeted destination query)
    time.sleep(2)
    status, body, duration = post_chat("Show me the details of my Jaipur trip", TIMEOUT_GROUP_2, auth_headers)
    content = str(body.get("content", ""))
    passed = status == 200 and duration <= TIMEOUT_GROUP_2 and "jaipur" in content.lower() and "day 1" in content.lower()
    record("Test 6: get_itinerary (filtered)", "Group 2", passed, duration, TIMEOUT_GROUP_2,
           f"HTTP {status}" if status != 200 else ("Exceeded timeout" if duration > TIMEOUT_GROUP_2 else ""))

    # =========================================================================
    # GROUP 3: CONVERSATIONAL MODIFICATION (Threshold: 30s)
    # =========================================================================
    print("\n--- GROUP 3: Conversational Modification & DB Verification ---")

    # Test 7a: update_itinerary over HTTP (Agentic recursion check)
    time.sleep(2)
    target_time = "09:00 AM"
    prompt_update = f"On Day 1 of my Jaipur trip, change the time of Amber Fort to {target_time}."
    status, body, duration = post_chat(prompt_update, TIMEOUT_GROUP_3, auth_headers)
    content = str(body.get("content", ""))
    passed_7a = status == 200 and duration <= TIMEOUT_GROUP_3 and len(content) > 20
    record("Test 7a: update_itinerary (Agentic Chat)", "Group 3", passed_7a, duration, TIMEOUT_GROUP_3,
           f"HTTP {status}" if status != 200 else ("Exceeded timeout" if duration > TIMEOUT_GROUP_3 else ""))

    # Test 7b: Direct REST DB Assertion (Did MongoDB actually update?)
    start_db = time.time()
    try:
        # Fetch Jaipur trip via REST
        trips_list = requests.get(TRIPS_URL, headers=auth_headers, timeout=5.0).json()
        jaipur_trip = next((t for t in trips_list if "jaipur" in (t.get("destination") or "").lower()), None)
        if not jaipur_trip:
            record("Test 7b: update_itinerary (DB REST Check)", "Group 3", False, time.time() - start_db, 5.0,
                   "Jaipur trip not found in GET /api/trips")
        else:
            trip_id = jaipur_trip["_id"]
            detail = requests.get(f"{TRIPS_URL}/{trip_id}", headers=auth_headers, timeout=5.0).json()
            plan = detail.get("dailyPlan", [])
            day_1_activities = plan[0].get("activities", []) if len(plan) > 0 else []
            amber_fort = next(
                (
                    a for a in day_1_activities
                    if "amber fort" in (a.get("activity") or a.get("location") or "").lower()
                ),
                None,
            )

            actual_time = amber_fort.get("time") if amber_fort else None
            db_duration = time.time() - start_db
            passed_7b = actual_time is not None and target_time in actual_time
            notes = "" if passed_7b else f"Expected time '{target_time}', found '{actual_time}'"
            record("Test 7b: update_itinerary (DB REST Check)", "Group 3", passed_7b, db_duration, 5.0, notes)
    except Exception as e:
        record("Test 7b: update_itinerary (DB REST Check)", "Group 3", False, time.time() - start_db, 5.0, str(e))

    # =========================================================================
    # GROUP 4: TRIP CREATION & GENERATION (Threshold: 45s)
    # =========================================================================
    print("\n--- GROUP 4: Trip Creation & Generation (Threshold: 45s) ---")

    # Test 8a: outer_trip over HTTP
    time.sleep(3)  # Pacing to respect Free-Tier 15 RPM
    prompt_create = "Plan a new 1-day trip to Agra with destination Agra and duration 1"
    status, body, duration = post_chat(prompt_create, TIMEOUT_GROUP_4, auth_headers)
    content = body.get("content", "") if isinstance(body, dict) else str(body)
    passed_8a = status == 200 and duration <= TIMEOUT_GROUP_4 and ("agra" in content.lower() or "created" in content.lower() or "trip" in content.lower())
    record("Test 8a: outer_trip (Creation & Plan)", "Group 4", passed_8a, duration, TIMEOUT_GROUP_4,
           f"HTTP {status}" if status != 200 else ("Exceeded timeout" if duration > TIMEOUT_GROUP_4 else ""))

    # Test 8b: Direct REST DB Assertion for created trip
    start_create_db = time.time()
    try:
        trips_list = requests.get(TRIPS_URL, headers=auth_headers, timeout=5.0).json()
        # Find the newly created Agra trip (most recent)
        agra_trips = [t for t in trips_list if "agra" in (t.get("destination") or "").lower()]
        agra_trip = agra_trips[-1] if agra_trips else None
        db_duration = time.time() - start_create_db
        if agra_trip:
            created_trip_id = agra_trip["_id"]
            # Fetch detail to verify canonical plan was generated
            detail = requests.get(f"{TRIPS_URL}/{created_trip_id}", headers=auth_headers, timeout=5.0).json()
            plan_len = len(detail.get("dailyPlan", []))
            passed_8b = (
                plan_len == 1
                and detail.get("status") == "draft"
                and detail.get("aiGenerationStatus") == "completed"
            )
            notes = (
                ""
                if passed_8b
                else (
                    f"status={detail.get('status')}, "
                    f"aiGenerationStatus={detail.get('aiGenerationStatus')}, "
                    f"Plan length={plan_len}"
                )
            )
            record("Test 8b: outer_trip (DB REST Check)", "Group 4", passed_8b, db_duration, 5.0, notes)
        else:
            record("Test 8b: outer_trip (DB REST Check)", "Group 4", False, db_duration, 5.0, "Agra trip not found in DB")
    except Exception as e:
        record("Test 8b: outer_trip (DB REST Check)", "Group 4", False, time.time() - start_create_db, 5.0, str(e))

    # Cleanup temporary test trip from MongoDB
    if created_trip_id:
        try:
            from databases import itineraries_collection
            itineraries_collection.delete_one({"_id": ObjectId(created_trip_id)})
            print(f"\n[CLEANUP] Deleted temporary test trip {created_trip_id} from MongoDB Atlas.")
        except Exception as e:
            print(f"\n[CLEANUP WARNING] Failed to delete test trip {created_trip_id}: {e}")

    # =========================================================================
    # SUMMARY SCOREBOARD
    # =========================================================================
    print("\n" + "=" * 80)
    print("SCOREBOARD")
    print("=" * 80)
    print(f"{'Test':<40} {'Group':<10} {'Status':<8} {'Latency':<10} {'Max':<8}")
    print("-" * 80)
    total_passed = 0
    for r in results:
        if r["status"] == "PASS":
            total_passed += 1
        print(f"{r['name']:<40} {r['group']:<10} {r['status']:<8} {r['duration']}s{'':<5} {r['threshold']}s")
    print("-" * 80)
    print(f"TOTAL: {total_passed}/{len(results)} passed.")
    print("=" * 80)

    if total_passed < len(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
