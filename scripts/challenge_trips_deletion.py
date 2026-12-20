"""
Empirical Adversarial Challenge Suite: Trip Deletion Lifecycle
Milestone 2 - Challenger 1

Validates:
1. Malformed IDs (empty string, 23 chars, 25 chars, uppercase hex, non-hex, special characters, whitespace)
2. Non-existent valid ObjectId (verifying 404)
3. Concurrency / race conditions (barrier-synchronized multi-threaded double-deletion)
4. Session reference nullification cascading
5. Absolute database integrity (zero impact on real user trips, 100% fixture cleanup)
"""

import os
import sys
import uuid
import threading
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from bson import ObjectId
from fastapi.testclient import TestClient

# Ensure root on sys.path
root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

from backend.main import app
import config
from databases import itineraries_collection, sessions_collection


def run_challenge_suite():
    if not config.INTERNAL_SERVICE_SECRET:
        config.INTERNAL_SERVICE_SECRET = "challenge-internal-secret"
    owner_oid = ObjectId()
    auth_headers = {
        "X-Internal-Secret": config.INTERNAL_SERVICE_SECRET,
        "X-User-Id": str(owner_oid),
        "X-User-Role": "user",
    }
    client = TestClient(app)
    results = {
        "passed": 0,
        "failed": 0,
        "details": []
    }

    def record_result(name, passed, detail=""):
        if passed:
            results["passed"] += 1
            results["details"].append(f"[PASS] {name} - {detail}")
            print(f"  ✓ {name}")
        else:
            results["failed"] += 1
            results["details"].append(f"[FAIL] {name} - {detail}")
            print(f"  ✗ {name}: {detail}")

    print("=== Step 0: Baseline Snapshot of Real User Trips ===")
    initial_trips = list(itineraries_collection.find({}, {"_id": 1, "title": 1, "destination": 1}))
    initial_trip_ids = {str(t["_id"]) for t in initial_trips}
    print(f"Found {len(initial_trips)} baseline trips in MongoDB Atlas: {initial_trip_ids}")

    # Helper to insert scratch trip
    def create_scratch_trip(tag="adversarial"):
        scratch_id = uuid.uuid4().hex[:10]
        doc = {
            "createdBy": owner_oid,
            "isActive": True,
            "title": f"__challenge_fixture_{tag}_{scratch_id}__",
            "destination": "Stress Test City",
            "duration": "2 Days",
            "budget": 100,
            "status": "draft",
            "createdAt": datetime.now(timezone.utc),
            "updatedAt": datetime.now(timezone.utc),
            "dailyPlan": [],
            "stops": [],
            "__v": 0,
        }
        res = itineraries_collection.insert_one(doc)
        return str(res.inserted_id)

    try:
        # =========================================================================
        # 1. Malformed IDs: Boundary & Special Character Vectors
        # =========================================================================
        print("\n=== Vector 1: Boundary & Adversarial Malformed IDs ===")

        # A: Length boundaries (23 chars, 25 chars)
        res_23 = client.delete("/api/trips/507f1f77bcf86cd79943901", headers=auth_headers)
        record_result(
            "Boundary: 23 chars hex returns 400",
            res_23.status_code == 400 and res_23.json().get("detail") == "Invalid trip_id format",
            f"status={res_23.status_code}, body={res_23.text}"
        )

        res_25 = client.delete("/api/trips/507f1f77bcf86cd799439011a", headers=auth_headers)
        record_result(
            "Boundary: 25 chars hex returns 400",
            res_25.status_code == 400 and res_25.json().get("detail") == "Invalid trip_id format",
            f"status={res_25.status_code}, body={res_25.text}"
        )

        # B: Non-hex characters
        res_nonhex1 = client.delete("/api/trips/507f1f77bcf86cd79943901g", headers=auth_headers)
        record_result(
            "Non-hex: 24 chars containing 'g' returns 400",
            res_nonhex1.status_code == 400 and res_nonhex1.json().get("detail") == "Invalid trip_id format",
            f"status={res_nonhex1.status_code}, body={res_nonhex1.text}"
        )

        res_nonhex2 = client.delete("/api/trips/zzzzzzzzzzzzzzzzzzzzzzzz", headers=auth_headers)
        record_result(
            "Non-hex: 24 'z' chars returns 400",
            res_nonhex2.status_code == 400 and res_nonhex2.json().get("detail") == "Invalid trip_id format",
            f"status={res_nonhex2.status_code}, body={res_nonhex2.text}"
        )

        # C: Whitespace variations
        res_spaces = client.delete("/api/trips/%20%20%20", headers=auth_headers)
        record_result(
            "Whitespace: URL-encoded spaces returns 400",
            res_spaces.status_code == 400 and res_spaces.json().get("detail") == "Invalid trip_id format",
            f"status={res_spaces.status_code}, body={res_spaces.text}"
        )

        padded_id = " 507f1f77bcf86cd799439011 "
        res_padded = client.delete(f"/api/trips/{padded_id}", headers=auth_headers)
        record_result(
            "Whitespace: Leading/trailing whitespace returns 400",
            res_padded.status_code == 400 and res_padded.json().get("detail") == "Invalid trip_id format",
            f"status={res_padded.status_code}, body={res_padded.text}"
        )

        # D: Special Characters, Traversal, Injection
        special_vectors = [
            ("Path Traversal", "..%2F..%2Fetc%2Fpasswd"),
            ("HTML/XSS", "%3Cscript%3Ealert(1)%3C%2Fscript%3E"),
            ("Punctuation / Symbols", "!@#$%^&*()_+"),
            ("JSON / NoSQL snippet", "%7B%22%24gt%22%3A%22%22%7D"),
            ("Literal None", "None"),
            ("Literal undefined", "undefined"),
            ("Literal null", "null"),
            ("Truncated short hex", "6ac29496"),
        ]

        for desc, vec in special_vectors:
            r = client.delete(f"/api/trips/{vec}", headers=auth_headers)
            # Should be 400 (or 404/405 if path resolution redirects), but never 500
            passed = r.status_code in [400, 404] and r.status_code != 500
            record_result(f"Adversarial string ({desc}) rejected safely", passed, f"status={r.status_code}")

        # E: Empty path parameter
        # DELETE /api/trips or /api/trips/ (FastAPI returns 405 Method Not Allowed)
        res_empty = client.delete("/api/trips", headers=auth_headers)
        record_result(
            "Empty ID: DELETE /api/trips returns 405 Method Not Allowed",
            res_empty.status_code == 405,
            f"status={res_empty.status_code}"
        )

        res_empty_slash = client.delete("/api/trips/", headers=auth_headers)
        record_result(
            "Empty ID: DELETE /api/trips/ returns 405 Method Not Allowed",
            res_empty_slash.status_code == 405,
            f"status={res_empty_slash.status_code}"
        )

        # F: Uppercase hex behavior
        print("\n=== Vector 2: Uppercase Hex Handling ===")
        # Test 1: Uppercase hex non-existent ID -> ObjectId.is_valid is True, returns 404
        upper_non_existent = "507F1F77BCF86CD799439011"
        res_upper_missing = client.delete(f"/api/trips/{upper_non_existent}", headers=auth_headers)
        record_result(
            "Uppercase hex (non-existent) returns 404 Not Found",
            res_upper_missing.status_code == 404 and res_upper_missing.json().get("detail") == "Trip not found",
            f"status={res_upper_missing.status_code}, body={res_upper_missing.text}"
        )

        # Test 2: Scratch trip deleted using uppercase hex string
        scratch_upper = create_scratch_trip(tag="upper_hex")
        res_upper_del = client.delete(f"/api/trips/{scratch_upper.upper()}", headers=auth_headers)
        record_result(
            "Uppercase hex (existing trip) successfully deleted (ObjectId case-insensitivity)",
            res_upper_del.status_code == 200 and res_upper_del.json().get("status") == "ok",
            f"status={res_upper_del.status_code}, body={res_upper_del.text}"
        )
        # Verify it's actually gone
        check_upper_db = itineraries_collection.find_one({"_id": ObjectId(scratch_upper)})
        record_result(
            "Uppercase hex target confirmed removed from DB",
            check_upper_db is None,
            f"doc={check_upper_db}"
        )

        # =========================================================================
        # 2. Non-existent valid ObjectIds (404 verification)
        # =========================================================================
        print("\n=== Vector 3: Non-existent Valid ObjectIds ===")
        non_existent_candidates = [
            "000000000000000000000000",
            "ffffffffffffffffffffffff",
            str(ObjectId()),  # Freshly generated random ObjectId
        ]
        for candidate in non_existent_candidates:
            # Ensure not in DB
            itineraries_collection.delete_one({"_id": ObjectId(candidate)})
            r_ne = client.delete(f"/api/trips/{candidate}", headers=auth_headers)
            record_result(
                f"Non-existent valid ObjectId ({candidate[:8]}...) returns 404",
                r_ne.status_code == 404 and r_ne.json().get("detail") == "Trip not found",
                f"status={r_ne.status_code}, body={r_ne.text}"
            )

        # =========================================================================
        # 3. Concurrency / Race Conditions: Multi-threaded Double Deletion
        # =========================================================================
        print("\n=== Vector 4: Concurrency & Race Conditions ===")
        
        # Scenario A: 10 concurrent threads racing to delete the SAME trip at the EXACT same instant
        concurrent_target_id = create_scratch_trip(tag="race_10")
        num_threads = 10
        barrier = threading.Barrier(num_threads)
        responses = []

        def worker():
            barrier.wait()  # Align all threads to fire simultaneously
            resp = client.delete(f"/api/trips/{concurrent_target_id}", headers=auth_headers)
            return resp.status_code, resp.json()

        with ThreadPoolExecutor(max_workers=num_threads) as executor:
            futures = [executor.submit(worker) for _ in range(num_threads)]
            for fut in as_completed(futures):
                responses.append(fut.result())

        status_counts = {}
        for status, body in responses:
            status_counts[status] = status_counts.get(status, 0) + 1

        print(f"  Race results (10 threads): {status_counts}")
        record_result(
            "Race Condition (10 threads): Exactly ONE thread succeeded with 200 OK",
            status_counts.get(200, 0) == 1,
            f"200 count = {status_counts.get(200, 0)}"
        )
        record_result(
            "Race Condition (10 threads): Remaining 9 threads received 404 Not Found",
            status_counts.get(404, 0) == (num_threads - 1),
            f"404 count = {status_counts.get(404, 0)}"
        )
        record_result(
            "Race Condition (10 threads): Zero 500 Internal Server Errors or corrupted statuses",
            all(s in [200, 404] for s in status_counts.keys()),
            f"unexpected statuses = {[s for s in status_counts if s not in (200, 404)]}"
        )
        # Verify document is gone
        in_db = itineraries_collection.find_one({"_id": ObjectId(concurrent_target_id)})
        record_result(
            "Race Condition target verified deleted from DB",
            in_db is None,
            f"doc={in_db}"
        )

        # Scenario B: High-stress 20 concurrent threads storm
        concurrent_target_id_20 = create_scratch_trip(tag="storm_20")
        num_threads_20 = 20
        barrier_20 = threading.Barrier(num_threads_20)
        responses_20 = []

        def worker_20():
            barrier_20.wait()
            resp = client.delete(f"/api/trips/{concurrent_target_id_20}", headers=auth_headers)
            return resp.status_code, resp.json()

        with ThreadPoolExecutor(max_workers=num_threads_20) as executor:
            futures = [executor.submit(worker_20) for _ in range(num_threads_20)]
            for fut in as_completed(futures):
                responses_20.append(fut.result())

        status_counts_20 = {}
        for status, body in responses_20:
            status_counts_20[status] = status_counts_20.get(status, 0) + 1

        print(f"  Storm results (20 threads): {status_counts_20}")
        record_result(
            "Storm (20 threads): Exactly ONE 200 OK, Nineteen 404s, zero 500s",
            status_counts_20.get(200, 0) == 1 and status_counts_20.get(404, 0) == 19,
            f"counts = {status_counts_20}"
        )

        # =========================================================================
        # 4. Session Reference Nullification (Cascading Integrity)
        # =========================================================================
        print("\n=== Vector 5: Session Reference Nullification Cascading ===")
        trip_for_session = create_scratch_trip(tag="session_ref")
        session_id = f"test_session_{uuid.uuid4().hex[:8]}"
        session_doc = {
            "id": session_id,
            "userId": str(owner_oid),
            "title": "Ephemeral Session for Deletion Cascade Test",
            "messages": [],
            "activeTripId": trip_for_session,
            "createdAt": datetime.now(timezone.utc).isoformat(),
            "updatedAt": datetime.now(timezone.utc).isoformat()
        }
        sessions_collection.insert_one(session_doc)

        # Delete the trip
        del_res = client.delete(f"/api/trips/{trip_for_session}", headers=auth_headers)
        record_result(
            "Trip deletion with active session reference succeeds (200)",
            del_res.status_code == 200,
            f"status={del_res.status_code}"
        )

        # Inspect session in DB
        updated_session = sessions_collection.find_one({"id": session_id})
        record_result(
            "Session activeTripId was nullified upon trip deletion",
            updated_session is not None and updated_session.get("activeTripId") is None,
            f"session activeTripId={updated_session.get('activeTripId') if updated_session else 'NONE'}"
        )

        # Clean up session fixture
        sessions_collection.delete_one({"id": session_id})

    finally:
        # =========================================================================
        # 5. Database Cleanup & Real Data Verification
        # =========================================================================
        print("\n=== Step Final: Fixture Cleanup & Real User Data Verification ===")
        # 1. Clean up any residual challenge fixtures
        del_cleanup = itineraries_collection.delete_many({"title": {"$regex": r"^__challenge_fixture_"}})
        print(f"Cleaned up {del_cleanup.deleted_count} challenge test fixtures.")

        # 2. Check baseline trips
        current_trips = list(itineraries_collection.find({}, {"_id": 1, "title": 1, "destination": 1}))
        current_trip_ids = {str(t["_id"]) for t in current_trips}

        baseline_intact = (current_trip_ids == initial_trip_ids)
        record_result(
            "Baseline real user trips in MongoDB Atlas remain 100% untouched",
            baseline_intact,
            f"initial={len(initial_trip_ids)}, current={len(current_trip_ids)}"
        )

        # Ensure no dangling challenge fixtures remain
        remaining_fixtures = itineraries_collection.count_documents({"title": {"$regex": r"^__challenge_fixture_"}})
        record_result(
            "Zero residual challenge fixtures remain in MongoDB Atlas",
            remaining_fixtures == 0,
            f"remaining_fixtures={remaining_fixtures}"
        )

    print("\n" + "=" * 50)
    print(f"CHALLENGE SUMMARY: {results['passed']} Passed, {results['failed']} Failed")
    print("=" * 50)
    return results


if __name__ == "__main__":
    res = run_challenge_suite()
    if res["failed"] > 0:
        sys.exit(1)
    sys.exit(0)
