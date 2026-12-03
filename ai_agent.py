from config import openai_client
import contextvars
import datetime
import json
import random
import time
import requests
from bson import ObjectId
from databases import db
from providers.maps import search_places, search_nearby, compute_route, fetch_place_details

_active_user_location = contextvars.ContextVar("_active_user_location", default=None)


def set_active_user_location(location):
    """Store request-scoped browser GPS coordinates cleanly across tool turns."""
    return _active_user_location.set(location)


def reset_active_user_location(token):
    """Restore previous location ContextVar token after chat turn completion."""
    _active_user_location.reset(token)

# db.select_collection('trips')


def outer_trip(arguments):
    trip_id = arguments.get('trip_id')
    if trip_id:
        # Retry case: skip trip creation and retry itinerary generation directly
        return generate_itinerary(trip_id, arguments)

    arguments['user_id'] = 'default'
    arguments['status'] = 'planning'
    arguments['created_at'] = datetime.datetime.now()
    arguments['tripPlan'] = []

    result = db['trips'].insert_one(arguments)
    trip_id = str(result.inserted_id)

    return generate_itinerary(trip_id, arguments)


def generate_itinerary(trip_id, arguments):
    oid = ObjectId(trip_id) if isinstance(trip_id, str) and ObjectId.is_valid(trip_id) else trip_id

    destination = arguments.get('destination')
    duration = arguments.get('duration')
    budget = arguments.get('budget', 'No budget specified')

    # If retrying with trip_id only, populate missing fields from existing trip document
    if not destination or not duration:
        existing_doc = db['trips'].find_one({'_id': oid})
        if existing_doc:
            destination = destination or existing_doc.get('destination')
            duration = duration or existing_doc.get('duration')
            if budget == 'No budget specified':
                budget = existing_doc.get('budget', 'No budget specified')

    prompt = f"""you are a master trip planner having experiene in the travel industry of decades now you are given a task to plan a trip itinerary from the following things mentioned below

    {destination}: is the place/destionation this trip will be to
    {duration}: will be how long this trip/itinerary would be 
    {budget}:if you are provided with this then this is the limit the expense of this trip should be 

    now using these elements the trip will be designed and the output will be while the output should only be in JSON :
    tripPlan:{{[
        day:[dayNumber,
            dayType,
            activities:[place, time, type ,reason ],
            stops: [place, time, type ]
    ]}}

    in this 
    day: the will contain data of each day
    dayNumber: the number of the day 
    dayType: the type/style of experience that this day would be around  
    activities: would be a list of all the activites planned on this day which will include the place of activity, time of visit, type of experience , and the reason why this place is recommended
    stops: are the places that are recomended during travel wether to just see or for meals 
    """

    last_error = None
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
            trip_plan = json.loads(raw_content.strip())
            plan_data = trip_plan.get('tripPlan', trip_plan) if isinstance(trip_plan, dict) else trip_plan

            db['trips'].update_one(
                {'_id': oid},
                {'$set': {'tripPlan': plan_data, 'status': 'completed'}}
            )
            return f'Trip itinerary generated and saved successfully for trip ID: {trip_id}'

        except Exception as e:
            last_error = e
            if attempt == 0:
                time.sleep(2)

    return f"Failed to generate itinerary for trip ID: {trip_id}. Error: {str(last_error)}. You can retry by calling outer_trip with trip_id='{trip_id}'."

def get_itinerary(arguments):
    query = {}
    for key, value in arguments.items():
        if value is not None and value != "":
            if isinstance(value, str):
                query[key] = {"$regex": f"{value}", "$options": "i"}
            else:
                query[key] = value

    print(f"[LOG-get_itinerary] Query: {query}")
    trips = list(db['trips'].find(query))

    if len(trips) == 0:
        return f"No trips found matching your request for {arguments.get('destination', 'the specified destination')}."

    elif len(trips) == 1:
        trip = trips[0]
        trip_id_str = str(trip.get('_id'))
        lines = [
            f"Trip ID: {trip_id_str}",
            f"Title: {trip.get('title', 'Trip to ' + str(trip.get('destination')))}",
            f"Destination: {trip.get('destination')}",
            f"Duration: {trip.get('duration')} days",
        ]
        if trip.get('budget'):
            lines.append(f"Budget: {trip.get('budget')}")
        if trip.get('start_date') and trip.get('end_date'):
            lines.append(f"Dates: {trip.get('start_date')} to {trip.get('end_date')}")
        if trip.get('description'):
            lines.append(f"Description: {trip.get('description')}")

        trip_plan = trip.get('tripPlan', [])
        if trip_plan:
            lines.append("\nItinerary Plan:")
            for day in trip_plan:
                day_num = day.get('dayNumber', '')
                day_type = day.get('dayType', '')
                lines.append(f"\nDay {day_num}: {day_type}")

                activities = day.get('activities', [])
                if activities:
                    lines.append("Activities:")
                    for act in activities:
                        if isinstance(act, dict):
                            place = act.get('place', '')
                            time_val = act.get('time', '')
                            act_type = act.get('type', '')
                            reason = act.get('reason', '')
                            time_str = f"{time_val} - " if time_val else ""
                            type_str = f" ({act_type})" if act_type else ""
                            reason_str = f": {reason}" if reason else ""
                            lines.append(f"- {time_str}{place}{type_str}{reason_str}")
                        else:
                            lines.append(f"- {act}")

                stops = day.get('stops', [])
                if stops:
                    lines.append("Stops / Meals:")
                    for stop in stops:
                        if isinstance(stop, dict):
                            place = stop.get('place', '')
                            time_val = stop.get('time', '')
                            stop_type = stop.get('type', '')
                            time_str = f"{time_val} - " if time_val else ""
                            type_str = f" ({stop_type})" if stop_type else ""
                            lines.append(f"- {time_str}{place}{type_str}")
                        else:
                            lines.append(f"- {stop}")
        else:
            lines.append("\nNo itinerary plan details found for this trip.")

        return "\n".join(lines)

    else:
        lines = [f"Found {len(trips)} trips matching your request. Please specify which one you would like to view:"]
        for i, trip in enumerate(trips, 1):
            trip_id_str = str(trip.get('_id'))
            title = trip.get('title', 'Untitled Trip')
            dest = trip.get('destination', 'Unknown')
            duration = f"{trip.get('duration', 'N/A')} days"
            dates = f"{trip.get('start_date', 'N/A')} to {trip.get('end_date', 'N/A')}" if trip.get('start_date') else "Dates not set"
            lines.append(f"{i}. [ID: {trip_id_str}] {title} - {dest} ({duration}, {dates})")
        return "\n".join(lines)


def update_itinerary(arguments=None, **kwargs):
    from bson import ObjectId
    trips = db['trips']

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
    except Exception as e:
        return {"status": "error", "message": f"Invalid trip_id format: {trip_id}"}

    if operation == "add":
        day_idx = int(day_number) - 1
        path = f"tripPlan.{day_idx}.{array_target}"
        place_name = activity_data.get('place')

        # Idempotency check: if activity already exists in this day, update rather than duplicate
        if place_name:
            existing = trips.find_one({
                "_id": oid,
                f"{path}.place": place_name
            })
            if existing:
                update_fields = {}
                for key, value in activity_data.items():
                    update_fields[f"{path}.$[elem].{key}"] = value
                result = trips.update_one(
                    {"_id": oid},
                    {"$set": update_fields},
                    array_filters=[{"elem.place": place_name}]
                )
                return {"status": "success", "operation": "add (updated existing)", "place": place_name}

        result = trips.update_one(
            {"_id": oid},
            {"$push": {path: activity_data}}
        )

    elif operation == "remove":
        path = f"tripPlan.{int(day_number) - 1}.{array_target}"
        result = trips.update_one(
            {"_id": oid},
            {"$pull": {path: {"place": place}}}
        )

    elif operation == "modify":
        index = int(day_number) - 1
        update_fields = {}
        for key, value in activity_data.items():
            update_fields[f"tripPlan.{index}.{array_target}.$[elem].{key}"] = value

        result = trips.update_one(
            {"_id": oid},
            {"$set": update_fields},
            array_filters=[{"elem.place": place}]
        )

    elif operation == "update_field":
        if field_name == "duration":
            try:
                field_value = int(field_value)
            except (ValueError, TypeError):
                pass

        result = trips.update_one(
            {"_id": oid},
            {"$set": {field_name: field_value}}
        )

    else:
        return {"status": "error", "message": f"Unknown operation: {operation}"}

    if result.modified_count == 0:
        return {"status": "error", "message": "No document was updated. Check trip_id, day_number, and place."}

    return {"status": "success", "operation": operation}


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
                    "budget": {
                        "type": "string",
                        "description": "budget of the trip in which we need to keep the trip",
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
                'description': "Retrieve existing trip itineraries from MongoDB. Call with no arguments to list all trips, or filter by destination and optional title.",
                'parameters': {
                    'type': 'object',
                    'properties': {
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

**outer_trip** — Call this when the user wants to plan a new trip. Collects destination and duration (required), plus optional fields like budget and trip style. Creates the trip and generates the full itinerary in one call. Do not call this if a trip already exists for this conversation. If itinerary generation failed previously, pass the existing trip_id to outer_trip(trip_id=...) on retry to resume generation without creating a duplicate trip document.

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

8. **Targeted itinerary retrieval:** When the conversation context or messages indicate an active trip (e.g. via "[Active Trip Context: trip_id=...]" or clear destination name), retrieve that specific trip directly using `get_itinerary({'trip_id': ...})` or `get_itinerary({'destination': ...})`. Do NOT call `get_itinerary({})` when the relevant trip is already identified.

## Behaviour
- Be concise. Confirm actions after they complete, not before.
- When an itinerary is created or updated, summarise what changed briefly.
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