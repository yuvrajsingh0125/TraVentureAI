from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from backend.auth import (
    AuthContext,
    can_delete_trip,
    can_read_trip,
    can_write_trip,
    get_current_user,
    scoped_trip_filter,
)
from backend.canonical_mapper import serialize_canonical_trip, to_canonical_daily_plan_and_stops
from backend.mongo_writes import canonical_update_one
from backend.schemas import TripDeleteResponse, TripPlanUpdateRequest
from databases import itineraries_collection, sessions_collection

router = APIRouter(prefix="/api/trips", tags=["trips"])


def _validate_trip_oid(trip_id: str) -> ObjectId:
    """Validate and convert a 24-hex trip ID string into a BSON ObjectId."""
    if not ObjectId.is_valid(trip_id):
        raise HTTPException(status_code=400, detail="Invalid trip_id format")
    return ObjectId(trip_id)


def _serialize_trip(doc, include_plan=False):
    """Serialize a MongoDB trip document into a canonical JSON-compatible dictionary."""
    return serialize_canonical_trip(doc, include_plan=include_plan)


@router.get("")
def list_trips(auth: AuthContext = Depends(get_current_user)):
    """
    List visible trips for the authenticated user without the heavy dailyPlan/tripPlan arrays.
    """
    cursor = itineraries_collection.find(scoped_trip_filter(auth), {"dailyPlan": 0, "tripPlan": 0})
    return [_serialize_trip(doc, include_plan=False) for doc in cursor]


@router.get("/{trip_id}")
def get_trip_detail(trip_id: str, auth: AuthContext = Depends(get_current_user)):
    """
    Get full trip details including complete day-by-day dailyPlan.
    """
    oid = _validate_trip_oid(trip_id)

    doc = itineraries_collection.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Trip not found")
    if not can_read_trip(doc, auth):
        raise HTTPException(status_code=403, detail="Permission denied")

    return _serialize_trip(doc, include_plan=True)


@router.patch("/{trip_id}/plan")
def update_trip_plan(
    trip_id: str,
    payload: TripPlanUpdateRequest,
    auth: AuthContext = Depends(get_current_user),
):
    """
    Update the embedded day-by-day canonical dailyPlan (and stops) directly from the UI canvas
    (supporting inline add, edit, remove, and reorder).
    """
    oid = _validate_trip_oid(trip_id)
    doc = itineraries_collection.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Trip not found")
    if not can_write_trip(doc, auth):
        raise HTTPException(status_code=403, detail="Permission denied")

    raw_days = [day.model_dump(exclude_none=True) for day in (payload.dailyPlan or [])]
    canonical_daily, extracted_stops = to_canonical_daily_plan_and_stops(raw_days)

    set_fields = {
        "dailyPlan": canonical_daily,
        "duration": f"{len(canonical_daily)} Days",
    }

    if payload.stops is not None:
        canonical_stops = []
        for idx, stop in enumerate(payload.stops):
            s_dict = stop.model_dump(exclude_none=True)
            stop_name = (s_dict.get("name") or s_dict.get("place") or "").strip()
            if not stop_name:
                continue
            entry = {
                "name": stop_name,
                "notes": s_dict.get("notes") if s_dict.get("notes") is not None else (s_dict.get("reason") or ""),
                "order": s_dict.get("order") if s_dict.get("order") is not None else idx,
            }
            for opt_key in ("day", "time", "type", "lat", "lng", "geocodeSource"):
                if s_dict.get(opt_key) is not None:
                    entry[opt_key] = s_dict[opt_key]
            canonical_stops.append(entry)
        set_fields["stops"] = canonical_stops
    elif payload.tripPlan is not None:
        set_fields["stops"] = extracted_stops

    result = canonical_update_one(itineraries_collection, {"_id": oid}, set_fields=set_fields)
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Trip not found")

    updated_doc = itineraries_collection.find_one({"_id": oid})
    return _serialize_trip(updated_doc, include_plan=True)


@router.delete("/{trip_id}", response_model=TripDeleteResponse)
def delete_trip(trip_id: str, auth: AuthContext = Depends(get_current_user)):
    """
    Delete a trip by its 24-character hexadecimal ObjectId after RBAC authorization,
    and nullify dangling references in the caller's sessions.
    """
    oid = _validate_trip_oid(trip_id)
    doc = itineraries_collection.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Trip not found")
    if not can_delete_trip(doc, auth):
        raise HTTPException(status_code=403, detail="Permission denied")

    result = itineraries_collection.delete_one({"_id": oid})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Trip not found")

    try:
        sessions_collection.update_many(
            {"activeTripId": trip_id, "userId": auth.user_id},
            {"$set": {"activeTripId": None}}
        )
    except Exception:
        pass

    return {
        "status": "ok",
        "message": f"Trip {trip_id} deleted successfully",
        "deleted_id": trip_id,
    }

