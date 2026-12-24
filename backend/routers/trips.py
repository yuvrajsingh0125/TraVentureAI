from datetime import datetime
from bson import ObjectId
from fastapi import APIRouter, HTTPException
from backend.schemas import TripDeleteResponse, TripPlanUpdateRequest
from databases import sessions_collection, trips_collection

router = APIRouter(prefix="/api/trips", tags=["trips"])


def _validate_trip_oid(trip_id: str) -> ObjectId:
    """Validate and convert a 24-hex trip ID string into a BSON ObjectId."""
    if not ObjectId.is_valid(trip_id):
        raise HTTPException(status_code=400, detail="Invalid trip_id format")
    return ObjectId(trip_id)


def _serialize_trip(doc, include_plan=False):
    """Serialize a MongoDB trip document into a clean, JSON-compatible dictionary."""
    if not doc:
        return None

    created_at = doc.get("created_at")
    if isinstance(created_at, datetime):
        created_at_str = created_at.isoformat()
    elif created_at is not None:
        created_at_str = str(created_at)
    else:
        created_at_str = None

    serialized = {
        "_id": str(doc.get("_id")),
        "title": doc.get("title") or f"Trip to {doc.get('destination', 'Unknown')}",
        "destination": doc.get("destination"),
        "origin": doc.get("origin"),
        "duration": doc.get("duration"),
        "budget": doc.get("budget"),
        "status": doc.get("status", "planning"),
        "created_at": created_at_str,
        "start_date": doc.get("start_date"),
        "end_date": doc.get("end_date")
    }

    if include_plan:
        serialized["tripPlan"] = doc.get("tripPlan", [])
        for optional_key in (
            "description",
            "budgetBreakdown",
            "diningOptions",
            "recommendedStays",
            "routeOverview",
            "destinationCoords",
        ):
            if optional_key in doc and doc.get(optional_key) is not None:
                serialized[optional_key] = doc.get(optional_key)

    return serialized


@router.get("")
def list_trips():
    """
    List all trips without the heavy tripPlan array.
    Used by frontend list / card views.
    """
    cursor = trips_collection.find({}, {"tripPlan": 0})
    return [_serialize_trip(doc, include_plan=False) for doc in cursor]


@router.get("/{trip_id}")
def get_trip_detail(trip_id: str):
    """
    Get full trip details including complete day-by-day tripPlan.
    """
    oid = _validate_trip_oid(trip_id)

    doc = trips_collection.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Trip not found")

    return _serialize_trip(doc, include_plan=True)


@router.patch("/{trip_id}/plan")
def update_trip_plan(trip_id: str, payload: TripPlanUpdateRequest):
    """
    Update the embedded day-by-day tripPlan directly from the UI canvas
    (supporting inline add, edit, remove, and reorder).
    """
    oid = _validate_trip_oid(trip_id)

    serialized_plan = [day.model_dump(exclude_none=True) for day in payload.tripPlan]
    result = trips_collection.update_one(
        {"_id": oid},
        {"$set": {"tripPlan": serialized_plan}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Trip not found")

    updated_doc = trips_collection.find_one({"_id": oid})
    return _serialize_trip(updated_doc, include_plan=True)


@router.delete("/{trip_id}", response_model=TripDeleteResponse)
def delete_trip(trip_id: str):
    """
    Delete a trip by its 24-character hexadecimal ObjectId.
    Validates ObjectId format, removes trip document from MongoDB Atlas 'trips' collection,
    and nullifies dangling references in sessions.
    """
    oid = _validate_trip_oid(trip_id)

    result = trips_collection.delete_one({"_id": oid})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Trip not found")

    try:
        sessions_collection.update_many(
            {"activeTripId": trip_id},
            {"$set": {"activeTripId": None}}
        )
    except Exception:
        pass

    return {
        "status": "ok",
        "message": f"Trip {trip_id} deleted successfully",
        "deleted_id": trip_id,
    }

