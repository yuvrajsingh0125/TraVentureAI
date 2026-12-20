from datetime import datetime, timezone
from typing import Any, Dict, Optional
from backend.canonical_mapper import to_canonical_budget_breakdown


def prepare_canonical_insert(doc: Dict[str, Any]) -> Dict[str, Any]:
    """
    Ensure a new itinerary document carries all required canonical defaults,
    Mongoose version/timestamps, empty PII arrays, and non-negative numeric budget.
    """
    now = datetime.now(timezone.utc)
    prepared = dict(doc)

    raw_budget_bd = prepared.get("budgetBreakdown")
    budget_bd, numeric_budget = to_canonical_budget_breakdown(raw_budget_bd, prepared.get("budget"))
    prepared["budget"] = numeric_budget
    if raw_budget_bd is not None or "budgetBreakdown" in prepared:
        prepared["budgetBreakdown"] = budget_bd
    else:
        prepared["budgetBreakdown"] = budget_bd

    try:
        traveler_count = int(prepared.get("travelerCount", 1))
    except (TypeError, ValueError):
        traveler_count = 1
    prepared["travelerCount"] = max(1, min(traveler_count, 50))

    prepared.setdefault("category", "leisure")
    prepared.setdefault("travelStyle", "balanced")
    prepared.setdefault("transportMode", "mixed")
    prepared.setdefault("accommodationType", "hotel")
    prepared.setdefault("description", "")
    prepared.setdefault("status", "draft")
    prepared.setdefault("aiGenerationStatus", "planning")
    prepared["isActive"] = prepared.get("isActive", True)
    prepared.setdefault("dailyPlan", [])
    prepared.setdefault("stops", [])

    prepared["bookings"] = []
    prepared["favorites"] = []
    prepared["reviews"] = []

    if not prepared.get("createdAt"):
        prepared["createdAt"] = now
    prepared["updatedAt"] = now
    prepared["__v"] = 0
    return prepared


def canonical_update_one(
    collection: Any,
    filter_query: Dict[str, Any],
    set_fields: Optional[Dict[str, Any]] = None,
    extra_ops: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
):
    """
    Execute a MongoDB update_one while always bumping Mongoose optimistic-concurrency
    `__v` and UTC `updatedAt`.
    """
    now = datetime.now(timezone.utc)
    update_doc: Dict[str, Any] = {}

    if extra_ops:
        for op, val in extra_ops.items():
            if isinstance(val, dict):
                update_doc[op] = dict(val)
            else:
                update_doc[op] = val

    merged_set = dict(update_doc.get("$set") or {})
    if set_fields:
        merged_set.update(set_fields)
    merged_set["updatedAt"] = now
    update_doc["$set"] = merged_set

    merged_inc = dict(update_doc.get("$inc") or {})
    merged_inc["__v"] = merged_inc.get("__v", 0) + 1
    update_doc["$inc"] = merged_inc

    return collection.update_one(filter_query, update_doc, **kwargs)
