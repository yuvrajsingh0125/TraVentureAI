"""
Unit tests for scripts/migrate_traventure_to_itineraries.py (--export-only, --dry-run, --execute).
Uses in-memory collection mocks and temporary directories; never touches live MongoDB.
"""

import os
import sys
import tempfile
import unittest
from bson import ObjectId, json_util

cur = os.path.abspath(os.path.dirname(__file__))
while cur and cur != os.path.dirname(cur):
    if os.path.exists(os.path.join(cur, "backend")):
        if cur not in sys.path:
            sys.path.insert(0, cur)
        break
    cur = os.path.dirname(cur)

from scripts.migrate_traventure_to_itineraries import (
    export_collections,
    run_dry_run,
    run_execute,
)


class InMemoryCollection:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def find(self, query=None):
        return list(self.docs)

    def find_one(self, query, projection=None):
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in query.items()):
                return dict(doc)
        return None

    def insert_one(self, doc):
        self.docs.append(dict(doc))

    def replace_one(self, query, doc, upsert=False):
        for idx, existing in enumerate(self.docs):
            if all(existing.get(k) == v for k, v in query.items()):
                self.docs[idx] = dict(doc)
                return
        if upsert:
            self.docs.append(dict(doc))


class InMemoryDB(dict):
    def __getitem__(self, key):
        if key not in self:
            super().__setitem__(key, InMemoryCollection())
        return super().__getitem__(key)


class TestMigrateScript(unittest.TestCase):
    def _sample_source_trip(self, trip_oid=None):
        return {
            "_id": trip_oid or ObjectId(),
            "user_id": "default",
            "title": "2-Day Jaipur Trip",
            "destination": "Jaipur",
            "origin": "Jaipur Airport",
            "duration": 2,
            "budget": "15000 INR",
            "status": "completed",
            "tripPlan": [
                {
                    "dayNumber": 1,
                    "dayType": "Arrival",
                    "activities": [{"place": "Hawa Mahal", "time": "10:00 AM", "type": "Heritage", "reason": "Iconic"}],
                    "stops": [{"place": "Bapu Bazaar", "time": "04:00 PM", "type": "Market"}],
                },
                {
                    "dayNumber": 2,
                    "dayType": "Forts",
                    "activities": [{"place": "Amber Fort", "time": "09:00 AM", "type": "Heritage", "reason": "Grand"}],
                    "stops": [],
                },
            ],
            "budgetBreakdown": {
                "currency": "INR",
                "totalEstimate": "15,000 INR",
                "categories": [
                    {"category": "Accommodation", "estimatedAmount": "7,000 INR"},
                    {"category": "Food & Dining", "estimatedAmount": "4,000 INR"},
                ],
            },
        }

    def test_export_only_writes_and_validates_bson_json(self):
        trip_oid = ObjectId()
        source_db = InMemoryDB({
            "trips": InMemoryCollection([self._sample_source_trip(trip_oid)]),
            "sessions": InMemoryCollection([{"id": "sess-1", "title": "Jaipur", "messages": []}]),
            "geocode_cache": InMemoryCollection([{"key": "hawa mahal::jaipur", "value": {"lat": 26.92, "lng": 75.82}}]),
        })
        target_db = InMemoryDB({"itineraries": InMemoryCollection([])})

        with tempfile.TemporaryDirectory() as tmpdir:
            paths = export_collections(source_db, target_db, tmpdir)
            self.assertEqual(
                set(paths.keys()),
                {"source_trips", "source_sessions", "source_geocode_cache", "target_itineraries"},
            )
            with open(paths["source_trips"], "r", encoding="utf-8") as fh:
                loaded = json_util.loads(fh.read())
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["_id"], trip_oid)

    def test_dry_run_validates_invariants_and_detects_collisions_with_zero_writes(self):
        trip_oid = ObjectId()
        owner_oid = str(ObjectId())
        source_db = InMemoryDB({
            "trips": InMemoryCollection([self._sample_source_trip(trip_oid)]),
        })
        target_db = InMemoryDB({"itineraries": InMemoryCollection([])})

        # Valid dry-run with default-owner-id
        report = run_dry_run(source_db, target_db, default_owner_id=owner_oid)
        self.assertEqual(report["transformed_count"], 1)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["collisions"], [])
        self.assertEqual(len(target_db["itineraries"].docs), 0)  # Zero writes!

        transformed = report["transformed_docs"][0]
        self.assertEqual(transformed["createdBy"], ObjectId(owner_oid))
        self.assertEqual(transformed["duration"], "2 Days")
        self.assertEqual(transformed["budget"], 15000.0)
        self.assertEqual(transformed["status"], "draft")
        self.assertEqual(transformed["aiGenerationStatus"], "completed")
        self.assertEqual(len(transformed["dailyPlan"]), 2)
        self.assertEqual(len(transformed["stops"]), 1)

        # Collision detection
        target_db["itineraries"].insert_one({"_id": trip_oid, "title": "Existing"})
        collision_report = run_dry_run(source_db, target_db, default_owner_id=owner_oid)
        self.assertEqual(collision_report["collisions"], [str(trip_oid)])

        # Missing owner error
        bad_report = run_dry_run(source_db, InMemoryDB(), default_owner_id=None)
        self.assertTrue(len(bad_report["errors"]) >= 1)

    def test_execute_requires_backups_and_is_idempotent(self):
        trip_oid = ObjectId()
        owner_oid = str(ObjectId())
        source_db = InMemoryDB({
            "trips": InMemoryCollection([self._sample_source_trip(trip_oid)]),
            "sessions": InMemoryCollection([{"id": "sess-1", "title": "Jaipur", "messages": []}]),
            "geocode_cache": InMemoryCollection([{"key": "hawa mahal::jaipur", "value": {"lat": 26.92, "lng": 75.82}}]),
        })
        target_db = InMemoryDB()

        with tempfile.TemporaryDirectory() as tmpdir:
            # Refuses to run without backups
            with self.assertRaises(RuntimeError):
                run_execute(source_db, target_db, backup_dir=tmpdir, default_owner_id=owner_oid)

            # Export backups first, then execute
            export_collections(source_db, target_db, tmpdir)
            res1 = run_execute(source_db, target_db, backup_dir=tmpdir, default_owner_id=owner_oid)
            self.assertEqual(res1["itineraries_upserted"], 1)
            self.assertEqual(res1["ai_sessions_upserted"], 1)
            self.assertEqual(res1["geocode_cache_upserted"], 1)
            self.assertEqual(len(target_db["itineraries"].docs), 1)
            self.assertEqual(target_db["itineraries"].docs[0]["_id"], trip_oid)

            # Re-running execute is idempotent (still 1 doc per collection)
            res2 = run_execute(source_db, target_db, backup_dir=tmpdir, default_owner_id=owner_oid)
            self.assertEqual(res2["itineraries_upserted"], 1)
            self.assertEqual(len(target_db["itineraries"].docs), 1)
            self.assertEqual(len(target_db["ai_sessions"].docs), 1)
            self.assertEqual(len(target_db["geocode_cache"].docs), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
