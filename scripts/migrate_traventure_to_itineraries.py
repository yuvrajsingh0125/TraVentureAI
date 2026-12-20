#!/usr/bin/env python3
"""
Migration utility: traventureai (trips, sessions, geocode_cache) -> canonical mean_mini DB (itineraries, ai_sessions, geocode_cache).

Supports:
  --export-only : Export source & target collections to timestamped bson.json_util JSON backups and verify parseability.
  --dry-run     : Transform every source trip via canonical_mapper + prepare_canonical_insert and validate invariants (0 writes).
  --execute     : Verify backups exist & parse cleanly, run validation, then idempotently upsert canonical docs preserving _id.
"""

import argparse
from datetime import datetime, timezone
import glob
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId, json_util
from pymongo import MongoClient

# Ensure repo root is on sys.path
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from backend.canonical_mapper import (  # noqa: E402
    parse_iso_date,
    to_canonical_budget_breakdown,
    to_canonical_daily_plan_and_stops,
    to_canonical_trip_summary,
)
from backend.mongo_writes import prepare_canonical_insert  # noqa: E402
from config import EFFECTIVE_MONGO_URI, MONGO_DB_NAME  # noqa: E402


def _parse_int_duration(raw_duration: Any, fallback: int = 1) -> int:
    if isinstance(raw_duration, (int, float)) and not isinstance(raw_duration, bool):
        return max(1, int(round(raw_duration)))
    if isinstance(raw_duration, str):
        m = re.search(r"\d+", raw_duration)
        if m:
            return max(1, int(m.group(0)))
    return fallback


def export_collections(
    source_db: Any,
    target_db: Any,
    backup_dir: str,
) -> Dict[str, str]:
    """
    Export source (trips, sessions, geocode_cache) and target (itineraries) to
    timestamped bson.json_util JSON files and validate each parses cleanly.
    """
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    targets = [
        ("source_trips", source_db["trips"]),
        ("source_sessions", source_db["sessions"]),
        ("source_geocode_cache", source_db["geocode_cache"]),
        ("target_itineraries", target_db["itineraries"]),
    ]

    written_paths: Dict[str, str] = {}
    for label, coll in targets:
        docs = list(coll.find({}))
        path = os.path.join(backup_dir, f"{label}_{ts}.json")
        payload = json_util.dumps(docs, indent=2)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(payload)

        # Immediately verify written JSON parses back cleanly
        with open(path, "r", encoding="utf-8") as fh:
            parsed = json_util.loads(fh.read())
        if not isinstance(parsed, list):
            raise RuntimeError(f"Backup validation failed for {path}: expected list, got {type(parsed).__name__}")
        written_paths[label] = path

    return written_paths


def verify_backups_exist(backup_dir: str) -> Dict[str, str]:
    """Ensure valid exported JSON backups exist for both source trips and target itineraries."""
    if not os.path.isdir(backup_dir):
        raise RuntimeError(f"Backup directory does not exist: '{backup_dir}'. Run --export-only first.")

    required_prefixes = ("source_trips_", "target_itineraries_")
    verified: Dict[str, str] = {}
    for prefix in required_prefixes:
        matches = sorted(glob.glob(os.path.join(backup_dir, f"{prefix}*.json")))
        if not matches:
            raise RuntimeError(
                f"Missing required backup file '{prefix}*.json' in '{backup_dir}'. Run --export-only first."
            )
        latest = matches[-1]
        try:
            with open(latest, "r", encoding="utf-8") as fh:
                parsed = json_util.loads(fh.read())
            if not isinstance(parsed, list):
                raise ValueError("Backup JSON root must be a list")
        except Exception as exc:
            raise RuntimeError(f"Corrupt or unreadable backup '{latest}': {exc}") from exc
        verified[prefix.rstrip("_")] = latest
    return verified


def transform_source_trip(
    raw_doc: Dict[str, Any],
    default_owner_id: Optional[str] = None,
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Transform a legacy traventureai.trips document into a canonical Itinerary document
    and return (transformed_doc, invariant_errors).
    """
    errors: List[str] = []

    raw_created_by = raw_doc.get("createdBy")
    created_by_oid: Optional[ObjectId] = None
    if isinstance(raw_created_by, ObjectId):
        created_by_oid = raw_created_by
    elif isinstance(raw_created_by, str) and ObjectId.is_valid(raw_created_by):
        created_by_oid = ObjectId(raw_created_by)
    elif default_owner_id and ObjectId.is_valid(default_owner_id):
        created_by_oid = ObjectId(default_owner_id)
    else:
        errors.append(
            f"Trip {raw_doc.get('_id')}: missing valid createdBy ObjectId and no valid --default-owner-id provided"
        )

    raw_plan = raw_doc.get("dailyPlan")
    if raw_plan is None:
        raw_plan = raw_doc.get("tripPlan") or []
    daily_plan, extracted_stops = to_canonical_daily_plan_and_stops(raw_plan)

    existing_stops = raw_doc.get("stops")
    if isinstance(existing_stops, list) and existing_stops and not extracted_stops:
        normalized_stops = []
        for idx, s in enumerate(existing_stops):
            if not isinstance(s, dict):
                continue
            name = (s.get("name") or s.get("place") or "").strip()
            if not name:
                continue
            entry = {
                "name": name,
                "notes": s.get("notes") if s.get("notes") is not None else (s.get("reason") or ""),
                "order": s.get("order") if s.get("order") is not None else idx,
            }
            for opt_key in ("day", "time", "type", "lat", "lng", "geocodeSource"):
                if s.get(opt_key) is not None:
                    entry[opt_key] = s[opt_key]
            normalized_stops.append(entry)
        stops = normalized_stops
    else:
        stops = extracted_stops

    destination = (raw_doc.get("destination") or "").strip()
    duration_int = _parse_int_duration(
        raw_doc.get("duration"),
        fallback=max(1, len(daily_plan)) if daily_plan else 1,
    )
    duration_str = f"{duration_int} Days"
    title = (raw_doc.get("title") or "").strip() or f"{duration_int}-Day {destination or 'Custom'} Trip"

    budget_bd, numeric_budget = to_canonical_budget_breakdown(
        raw_doc.get("budgetBreakdown"),
        raw_doc.get("budget"),
    )
    trip_summary = raw_doc.get("tripSummary")
    if not isinstance(trip_summary, dict):
        trip_summary = to_canonical_trip_summary(
            daily_plan,
            raw_doc.get("routeOverview"),
            raw_doc.get("diningOptions"),
        )

    raw_status = raw_doc.get("status", "draft")
    if raw_status in ("published", "archived", "draft"):
        canonical_status = raw_status
    else:
        canonical_status = "draft"

    ai_gen_status = raw_doc.get("aiGenerationStatus")
    if not ai_gen_status:
        if raw_status == "completed":
            ai_gen_status = "completed"
        elif raw_status == "planning":
            ai_gen_status = "planning"
        else:
            ai_gen_status = "idle"

    start_date = parse_iso_date(raw_doc.get("startDate") or raw_doc.get("start_date"))
    end_date = parse_iso_date(raw_doc.get("endDate") or raw_doc.get("end_date"))
    created_at = parse_iso_date(raw_doc.get("createdAt") or raw_doc.get("created_at"))

    base_doc: Dict[str, Any] = {
        "_id": raw_doc.get("_id"),
        "title": title,
        "destination": destination,
        "origin": raw_doc.get("origin"),
        "startDate": start_date,
        "endDate": end_date,
        "duration": duration_str,
        "budget": numeric_budget,
        "budgetBreakdown": budget_bd,
        "travelerCount": raw_doc.get("travelerCount", 1),
        "category": raw_doc.get("category") or "leisure",
        "travelStyle": raw_doc.get("travelStyle") or "balanced",
        "transportMode": raw_doc.get("transportMode") or "mixed",
        "accommodationType": raw_doc.get("accommodationType") or "hotel",
        "description": (raw_doc.get("description") or "").strip(),
        "status": canonical_status,
        "aiGenerationStatus": ai_gen_status,
        "isActive": raw_doc.get("isActive", True),
        "dailyPlan": daily_plan,
        "stops": stops,
        "tripSummary": trip_summary,
    }
    if created_by_oid is not None:
        base_doc["createdBy"] = created_by_oid
    if created_at is not None:
        base_doc["createdAt"] = created_at

    for opt_key in ("destinationCoords", "recommendedStays", "diningOptions", "routeOverview"):
        if raw_doc.get(opt_key) is not None:
            base_doc[opt_key] = raw_doc[opt_key]

    prepared = prepare_canonical_insert(base_doc)

    # Canonical invariant checks
    if not prepared.get("title"):
        errors.append(f"Trip {raw_doc.get('_id')}: empty title")
    if not prepared.get("destination"):
        errors.append(f"Trip {raw_doc.get('_id')}: empty destination")
    if not isinstance(prepared.get("createdBy"), ObjectId):
        errors.append(f"Trip {raw_doc.get('_id')}: createdBy must be a valid ObjectId")
    budget_val = prepared.get("budget")
    if not isinstance(budget_val, (int, float)) or isinstance(budget_val, bool) or budget_val < 0:
        errors.append(f"Trip {raw_doc.get('_id')}: invalid numeric budget {budget_val!r}")
    parsed_dur = _parse_int_duration(prepared.get("duration"), fallback=0)
    if len(prepared.get("dailyPlan") or []) != parsed_dur:
        errors.append(
            f"Trip {raw_doc.get('_id')}: len(dailyPlan)={len(prepared.get('dailyPlan') or [])} != parseInt(duration)={parsed_dur}"
        )

    return prepared, errors


def run_dry_run(
    source_db: Any,
    target_db: Any,
    default_owner_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Transform and validate all source trips against canonical invariants and check
    for _id collisions in target_db['itineraries'], performing ZERO writes.
    """
    source_trips = list(source_db["trips"].find({}))
    transformed_docs: List[Dict[str, Any]] = []
    errors: List[str] = []
    collisions: List[str] = []

    for raw in source_trips:
        doc, doc_errors = transform_source_trip(raw, default_owner_id=default_owner_id)
        errors.extend(doc_errors)

        doc_id = doc.get("_id")
        if doc_id is not None:
            existing = target_db["itineraries"].find_one({"_id": doc_id}, {"_id": 1})
            if existing is not None:
                collisions.append(str(doc_id))

        transformed_docs.append(doc)

    return {
        "source_trips_count": len(source_trips),
        "transformed_count": len(transformed_docs),
        "errors": errors,
        "collisions": collisions,
        "transformed_docs": transformed_docs,
    }


def run_execute(
    source_db: Any,
    target_db: Any,
    backup_dir: str,
    default_owner_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Verify backups exist, validate transformed trips, and idempotently upsert
    canonical itineraries (plus ai_sessions and geocode_cache) preserving _id.
    """
    verify_backups_exist(backup_dir)
    dry_report = run_dry_run(source_db, target_db, default_owner_id=default_owner_id)
    if dry_report["errors"]:
        raise RuntimeError(
            "Migration aborted due to canonical validation errors:\n- " + "\n- ".join(dry_report["errors"])
        )

    upserted_trips = 0
    for doc in dry_report["transformed_docs"]:
        doc_id = doc.get("_id")
        if doc_id is not None:
            target_db["itineraries"].replace_one({"_id": doc_id}, doc, upsert=True)
        else:
            target_db["itineraries"].insert_one(doc)
        upserted_trips += 1

    upserted_sessions = 0
    for sess in source_db["sessions"].find({}):
        sess_copy = dict(sess)
        sess_copy.pop("_id", None)
        if sess_copy.get("id"):
            target_db["ai_sessions"].replace_one({"id": sess_copy["id"]}, sess_copy, upsert=True)
            upserted_sessions += 1

    upserted_cache = 0
    for item in source_db["geocode_cache"].find({}):
        item_copy = dict(item)
        item_copy.pop("_id", None)
        if item_copy.get("key"):
            target_db["geocode_cache"].replace_one({"key": item_copy["key"]}, item_copy, upsert=True)
            upserted_cache += 1

    return {
        "itineraries_upserted": upserted_trips,
        "ai_sessions_upserted": upserted_sessions,
        "geocode_cache_upserted": upserted_cache,
        "collisions_overwritten": len(dry_report["collisions"]),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Migrate traventureai data into canonical mean_mini itineraries.")
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument("--export-only", action="store_true", help="Export source & target JSON backups only")
    mode_group.add_argument("--dry-run", action="store_true", help="Validate transformations with zero DB writes")
    mode_group.add_argument("--execute", action="store_true", help="Verify backups and execute idempotent upserts")

    parser.add_argument("--default-owner-id", default=None, help="Fallback 24-hex ObjectId for createdBy")
    parser.add_argument("--backup-dir", default="./backups/pre_migration", help="Directory for JSON backups")
    parser.add_argument("--source-uri", default=EFFECTIVE_MONGO_URI, help="Source MongoDB URI")
    parser.add_argument("--source-db", default="traventureai", help="Source MongoDB DB name (default: traventureai)")
    parser.add_argument("--target-uri", default=EFFECTIVE_MONGO_URI, help="Target MongoDB URI")
    parser.add_argument("--target-db", default=MONGO_DB_NAME, help="Target MongoDB DB name")
    args = parser.parse_args(argv)

    source_client = MongoClient(args.source_uri)
    target_client = source_client if args.target_uri == args.source_uri else MongoClient(args.target_uri)
    try:
        source_db = source_client[args.source_db]
        target_db = (
            target_client[args.target_db]
            if args.target_db
            else target_client.get_default_database(default="quotes_app")
        )

        if args.export_only:
            paths = export_collections(source_db, target_db, args.backup_dir)
            print("Exported & validated backups:")
            for label, path in paths.items():
                print(f"  {label}: {path}")
            return 0

        if args.dry_run:
            report = run_dry_run(source_db, target_db, default_owner_id=args.default_owner_id)
            print(
                f"Dry-run summary: source_trips={report['source_trips_count']}, "
                f"transformed={report['transformed_count']}, "
                f"errors={len(report['errors'])}, collisions={len(report['collisions'])}"
            )
            for err in report["errors"]:
                print(f"  [ERROR] {err}")
            for col in report["collisions"]:
                print(f"  [COLLISION] _id={col} already exists in target itineraries")
            return 1 if (report["errors"] or report["collisions"]) else 0

        if args.execute:
            res = run_execute(
                source_db,
                target_db,
                backup_dir=args.backup_dir,
                default_owner_id=args.default_owner_id,
            )
            print(
                f"Execute complete: itineraries_upserted={res['itineraries_upserted']}, "
                f"ai_sessions_upserted={res['ai_sessions_upserted']}, "
                f"geocode_cache_upserted={res['geocode_cache_upserted']}"
            )
            return 0
    finally:
        if target_client is not source_client:
            target_client.close()
        source_client.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
