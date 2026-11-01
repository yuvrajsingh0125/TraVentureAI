# Context Handoff — Traventure

## Current State

Core agentic loop is working end-to-end. Trip creation, itinerary generation, and MongoDB persistence are all confirmed working. Ready to write `get_itinerary`.

---

## What Was Done (All Previous Sessions)

### Conversation History Fix (Completed)
- Switched from OpenAI Responses API to Chat Completions API
- Changed `st.session_state.messages` field from `text` to `content`
- Full conversation history passed to LLM on every call

### Tool Definition Format Fix (Completed)
- Updated all tool definitions to Chat Completions format
- Tools correctly nest name, description, parameters inside a `function` key

### Response Parsing Rewrite (Completed)
- Branches on `finish_reason`: `'stop'` for plain text, `'tool_calls'` for function dispatch
- Removed double `json.loads` bug on tool arguments

### LLM Provider (Decided and Working)
- Google AI Studio, Gemini 3.1 Flash-Lite
- `base_url`: `https://generativelanguage.googleapis.com/v1beta/openai/`
- `model`: `gemini-3.1-flash-lite`
- Free tier: 500 RPD, sufficient for active development

### Dead Code Cleanup (Completed)
- Stale imports from `caller_agent` removed from `dashboard.py` and `execute_calls.py`
- Those pages are now stub-only
- `caller_agent.py` is dead code — not deleted yet but not imported anywhere

### Trip Data Model (Finalized and Locked)
```
trip
  title, destination, start_date, end_date,
  duration, budget, budgetBreakdown,
  description, tripSummary, status, created_at

  tripPlan: [
    day
      dayNumber, dayType
      activities: [ { place, time, type, reason } ]
      stops: [ { place, time, type } ]
  ]
```
- `activities` = things you do at a destination (museum, hike, market)
- `stops` = logistical waypoints between/around activities (meals, rest, transit)
- `budgetBreakdown` deferred — comes after itinerary generation
- Weather deferred — no API integrated yet
- MongoDB confirmed as correct DB — decision is locked

### Tool Registry (Completed)
- Registry in `ai_agent.py` maps tool names to `{'function': fn, 'schema': schema}`
- `tools` list for LLM extracted dynamically from registry
- Dispatch: `result = registry[function_name]['function'](arguments)`

### Database Architecture (Decided and Locked)
- MongoDB database: `traventureai`, collection: `trips`
- DNS fix applied in `databases.py` for Atlas SRV resolution on local Wi-Fi
- `DBHelper` class kept but NOT used for travel tools — too much overhead at current scale
- Module-level `db = mongo_client['traventureai']` imported directly into tool files
- Each tool selects its own collection locally: `db['trips']`
- `DBHelper` preserved for future use (RAG, multiple collections, MegaDelegateAI layer)

### `outer_trip` + `generate_itinerary` (Completed and Tested)
- `outer_trip` is the LLM-facing registered function
- **Idempotency on Retry**: Accepts optional `trip_id`. If `trip_id` is passed, skips document insertion and calls `generate_itinerary` directly for that existing trip.
- **User Scoping Placeholder**: Documents are inserted with `"user_id": "default"` for future multi-user auth support.
- **Retry Mechanism**: `generate_itinerary` performs 1 internal retry with a 2-second backoff. On final failure, returns the `trip_id` in the error response so the LLM can resume generation on the same document without inserting duplicates.
- It inserts the trip document into MongoDB, then calls `generate_itinerary` internally
- `generate_itinerary` calls the LLM with a structured prompt, parses the JSON response, updates the trip document with `tripPlan` and `status='completed'`.
- Schema: Required: `destination`, `duration`. Optional: `trip_id`, `start_date`, `end_date`, `budget`, `title`, `description`
- `status='planning'` and `created_at` added by code, not LLM
- `tripPlan=[]` initialized at insert, populated by `generate_itinerary`
- **End-to-end test passed** — full trip document with populated `tripPlan` confirmed in MongoDB Atlas `traventureai.trips`

### Agentic Loop (Confirmed Working)
- User message → LLM → `tool_calls` finish reason → dispatch → `outer_trip` → MongoDB insert → `generate_itinerary` → LLM generates plan → MongoDB update → tool result appended → LLM called again → final response to user
- `tool_call_id` correctly passed in tool result message
- Recursive `agentic_task` call after tool execution works correctly

### Confirmation Flow (Decided)
- User confirms in plain chat ("yes", "looks good")
- LLM recognizes confirmation and calls `outer_trip` with parameters it already has
- No separate non-LLM confirmation path — premature complexity

---

### `get_itinerary` (Completed and Tested)
- LLM-facing registered function in `registry`
- Query: Queries `db['trips']` using case-insensitive regex for `destination` and optional `title`. Calling with empty arguments queries `{}` to return all trips.
- Schema: `destination` is optional (`required: []`), allowing the LLM to call it with `{}` to list all trips.
- Branching logic:
  - `len == 0`: Returns clean "No trips found matching your request" message, prompting LLM to offer new trip creation
  - `len == 1`: Formats metadata (Trip ID, title, destination, duration, budget, dates, description) and day-by-day plan (activities, stops) into plain structured text
  - `len > 1`: Lists matching trips with Trip ID, title, duration, and dates, asking the user to clarify which trip they want to view
- Channel-agnostic formatting: Pure structured plain text with zero markdown emojis or headers to avoid UI leakage into non-markdown channels (voice/WhatsApp)
- **Downstream compatibility fix**: Explicitly serializes `_id` as a string (`Trip ID: <str(id)>`) so downstream tools like `update_itinerary` receive a valid hexadecimal ID string.
- **End-to-end test passed**: Tested against live MongoDB `McLeod Ganj` trip (full itinerary retrieved) and non-existent `Delhi` trip (graceful fallback prompt)

---

### `update_itinerary` (Completed)
- LLM-facing registered function in `registry`
- Supported operations:
  - `add`: Appends an item to `tripPlan.<index>.<activities|stops>` using `$push`
  - `remove`: Pulls an item matching `{"place": place}` from target day using `$pull`
  - `modify`: Dynamically sets fields on matching activity using MongoDB positional placeholder `$set` and `array_filters=[{"elem.place": place}]`
  - `update_field`: Directly updates top-level trip document fields (e.g., `budget`, `title`, `duration`) with automatic integer coercion for `duration`
- Key design points:
  - `trip_id` converted safely to `bson.ObjectId` with try/except validation
  - `day_number - 1` converts 1-based human day numbers to 0-based list indices
  - Checks `modified_count == 0` to return actionable errors if ID or place name wasn't found
  - Function signature accepts both `arguments` dictionary (standard agentic dispatch) and keyword args
- Full JSON schema registered in `registry['update_itinerary']` with `array_target` enum and nested optional `activity_data` schema.

---

### System Prompt & Fetch-Before-Update Flow (Completed)
- Embedded `SYSTEM_PROMPT` defining Traventure persona, tool capabilities, behavior, and hard rules:
  - Enforces mandatory Read-Before-Write (`get_itinerary` before `update_itinerary`) for exact string matching.
  - Requires using exact `trip_id` returned by `get_itinerary`.
  - Disallows hallucinating external data (weather, live bookings).
  - Enforces one active trip per conversation.
  - Requires clarifying questions for ambiguous requests.
- Integrated into `pages/save_tasks.py` (`st.session_state.messages` initialized with system message; UI ignores system role when rendering).
- Integrated into `ai_agent.py` (`agentic_task` ensures `messages[0]` is the system prompt if missing).

---

### Maps & Places Provider Abstraction & Tools (Completed and Tested)
- **Provider Abstraction (`providers/maps.py`):**
  - All direct HTTP communication with Google Maps Platform is encapsulated in `providers/maps.py`.
  - Uses modern **Google Places API (New)** and **Google Routes API (New)** with `POST` requests and `X-Goog-FieldMask` to limit billed fields.
  - `search_places(query, place_type=None, location=None, max_results=5)`: Wraps Text Search with optional category filter and location bias.
  - `search_nearby(latitude, longitude, place_type=None, radius=1500, max_results=5)`: Wraps Nearby Search around coordinates.
  - `compute_route(origin, destination, mode="DRIVE")`: Wraps Routes API for distance, duration, and route summaries.
  - Normalizes responses into clean Python dicts with human-friendly price tiers (`$`, `$$`, `$$$`).
- **5 Registered Travel Tools in `ai_agent.py`:**
  - `find_places`: General tourist attractions, sights, landmarks.
  - `find_hotels`: Destination hotel search with real ratings, reviews, and booking/map links.
  - `find_restaurants`: Dining options with optional cuisine filters.
  - `find_nearby`: Coordinate-based nearby search.
  - `get_directions`: Route distance, transit duration, and road summaries.
- **End-to-End Test Passed:** Verified live lookups against Manali hotels, Hadimba Temple, and Solang Valley route calculations.

---

### FastAPI Gateway Layer & Boundary Verification (Completed and Tested)
- **Directory Structure (`backend/`)**:
  - `backend/main.py`: FastAPI application with CORS middleware and `/health` route.
  - `backend/schemas.py`: Pydantic models for `ChatMessage`, `ChatRequest`, `ChatResponse`.
  - `backend/routers/chat.py`: Synchronous `POST /api/chat` endpoint executing `agentic_task` in FastAPI's background threadpool.
  - `backend/routers/trips.py`: Direct MongoDB endpoints (`GET /api/trips` list view and `GET /api/trips/{trip_id}` detail view).
- **Automated Smoke Test (`scripts/smoke_test_api.py`)**:
  - **10/10 Tests Passed** across 4 risk groups with strict latency thresholds:
    - Group 1 (Maps/Discovery): `find_hotels` (5.2s), `find_places` (4.1s), `find_restaurants` (7.8s), `find_nearby` (5.2s), `get_directions` (5.5s) (all well under 15s max).
    - Group 2 (Retrieval): `get_itinerary` targeted query (6.0s / 15s max).
    - Group 3 (Modification): `update_itinerary` agentic chat (5.8s / 30s max) + direct REST DB confirmation (0.2s / 5s max).
    - Group 4 (Creation): `outer_trip` plan generation (7.7s / 45s max) + direct REST DB confirmation (0.05s / 5s max) + automated MongoDB cleanup.
- **Resilience Enhancement in `ai_agent.py`**:
  - Added internal retry loop with 3s backoff around `openai_client.chat.completions.create` to gracefully handle Free-Tier 15 RPM rate limits.

---

## Next Session — Start Here

### Immediate Task: Scaffold & Build React Web Frontend (`frontend/`)

**Goal:** Build the React web frontend connected to the verified FastAPI backend.
- Initialize Vite + React with Tailwind CSS in `frontend/`.
- Build the **Split-Screen Trip Workspace**:
  - Left pane: Chat interface connected to `POST /api/chat`.
  - Right pane: Visual day-by-day itinerary view pulling from `GET /api/trips/{trip_id}`.
- Add interactive Map component (Leaflet / MapLibre) for route and place visualization.

---

## Architecture Principles (Do Not Violate)

- Travel tools belong in Traventure, not MegaDelegateAI
- Providers stay behind abstractions — LLM never knows which external API implements a tool
- MegaDelegateAI must not depend on Traventure
- Do not build Redis or sliding window memory until full session history is a real problem
- `tripPlan` is nested inside the trip document — do not split into a separate collection
- `DBHelper` is not instantiated per tool — import `db` directly at module level
- `generate_itinerary` is not in the tool registry — it is called internally by `outer_trip` only

---

## Important Files

- `ai_agent.py` — agent loop, tool registry, `outer_trip`, `generate_itinerary`, dispatch
- `databases.py` — MongoClient, `db` reference, `DBHelper` class, DNS fix
- `app.py` — Streamlit UI, session state, conversation history
- `pages/save_tasks.py`, `pages/dashboard.py`, `pages/execute_calls.py` — old pages, stub-only, low priority
- `caller_agent.py` — dead code, not imported anywhere
- `Traventure_Project_Plan.md`
- `MegaDelegateAI_Project_Plan.md`

---

## Key Facts

- Conversation history works within a single Streamlit session only — resets on app restart
- No Redis yet — session state in Streamlit memory only
- MegaDelegateAI extraction has not started — intentionally deferred
- Mean Mini useful references: dailyPlan structure, deterministic duration parsing, TripAnalyzer concept. Everything else irrelevant.
- Prompt quality in `generate_itinerary` is functional but loose — improve after core tools are done

---

## Constraints

- 8-12 hours per week due to MCL internship
- Free tier only — no paid API spend
- MegaDelegateAI allowed to remain incomplete at 3-4 month mark
