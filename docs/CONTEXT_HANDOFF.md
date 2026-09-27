# Context Handoff

## Current State

The repository is transitioning from a generic task automation prototype to the Traventure travel assistant. The core agent loop has been refactored, conversation history is working end-to-end, LLM provider switched to Google AI Studio, tool registry implemented, trip data model finalized, and database architecture decisions made. Ready to write the first travel tool.

---

## What Was Done (All Previous Sessions)

### Conversation History Fix (Completed)
- Switched from OpenAI Responses API to Chat Completions API
- Changed `st.session_state.messages` field from `text` to `content`
- Full conversation history passed to LLM on every call
- Verified working

### Tool Definition Format Fix (Completed)
- Updated all tool definitions to Chat Completions format
- Tools correctly nest name, description, parameters inside a `function` key

### Response Parsing Rewrite (Completed)
- Branches on `finish_reason`: `'stop'` for plain text, `'tool_calls'` for function dispatch
- Removed double `json.loads` bug on tool arguments

### LLM Provider Switch (Completed)
- Gemini 3.1 Flash-Lite via Google AI Studio
- `base_url`: `https://generativelanguage.googleapis.com/v1beta/openai/`
- `model`: `gemini-3.1-flash-lite`
- Free tier: 500 RPD, sufficient for active development

### Dead Code Cleanup (Completed)
- Removed dead commented-out code from `ai_agent.py`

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

### Database Architecture (Decided This Session)
- New MongoDB database: `traventureai`, collection: `trips`
- DNS fix applied in `databases.py` for Atlas SRV resolution on local Wi-Fi
- `DBHelper` class kept but NOT used for travel tools at current scale — too much overhead
- Module-level `db = mongo_client['traventureai']` imported directly into tool files
- Each tool selects its own collection locally: `db['trips']` — no module-level collection lock
- `DBHelper` preserved for future use (RAG, multiple collections per module, MegaDelegateAI layer)

### outer_trip Schema (Decided This Session)
- The LLM-facing registered function is `outer_trip` — not `create_trip` directly
- LLM calls `outer_trip` once on user confirmation; it chains `create_trip` → `generate_itinerary` internally without LLM involvement between them
- Schema finalized:
  - Required: `destination`, `duration` (integer, number of days)
  - Optional: `start_date`, `end_date`, `budget`, `title`, `description`
  - `status='planning'` and `created_at` added by code, not LLM
  - `tripPlan=[]` initialized as empty list at creation
- `generate_itinerary` receives `trip_id` from `create_trip` insert result — this is the chain link

### Confirmation Flow (Decided)
- User confirms in plain chat ("yes", "looks good")
- LLM recognizes confirmation and calls `outer_trip` with parameters it already has
- No separate non-LLM confirmation path — that's premature complexity
- Multi-option UI (buttons, "enter your own") noted as a future frontend enhancement, not current priority

---

## Current Known Issues

- Old task-based tool definitions still in registry — replace when writing travel tools
- `outer_trip` function not yet written — next task

---

## Next Session — Start Here

### Immediate Task: Write `outer_trip`

The function chains two operations:

**Step 1 — `create_trip` (inline, not a nested def):**
- Takes `arguments` dict from LLM
- Adds `status='planning'`, `created_at=datetime.now()`, `tripPlan=[]`
- Inserts into `db['trips']`
- Captures and returns `inserted_id`

**Step 2 — `generate_itinerary(trip_id, arguments)`:**
- Receives `inserted_id` from step 1
- Calls LLM to generate structured `tripPlan` array based on destination, duration, budget, style
- Does `update_one` on trips collection using `trip_id` to set `tripPlan`

**Key constraint:** `generate_itinerary` cannot run before `create_trip` — it needs the `trip_id`. Sequential, not parallel.

**Then:**
1. Register `outer_trip` in registry, remove old task tools
2. Write `get_itinerary` tool
3. Write `update_itinerary` tool

---

## Architecture Principles (Do Not Violate)

- Travel tools belong in Traventure, not MegaDelegateAI
- Providers stay behind abstractions — LLM never knows which external API implements a tool
- MegaDelegateAI must not depend on Traventure
- Do not build Redis or sliding window memory until full session history is a real problem
- `tripPlan` is nested inside the trip document — do not split into a separate collection
- `DBHelper` is not instantiated per tool — import `db` directly at module level

---

## LLM Provider

- Google AI Studio, Gemini 3.1 Flash-Lite
- `base_url`: `https://generativelanguage.googleapis.com/v1beta/openai/`
- `model`: `gemini-3.1-flash-lite`
- Free tier: 500 RPD

---

## Important Files

- `ai_agent.py` — agent loop, tool registry, dispatch
- `databases.py` — MongoClient, db reference, DBHelper class, DNS fix
- `app.py` — Streamlit UI, session state, conversation history
- `pages/save_tasks.py`, `pages/dashboard.py`, `pages/execute_calls.py` — old pages, low priority
- `Traventure_Project_Plan.md`
- `MegaDelegateAI_Project_Plan.md`

---

## Key Facts

- Conversation history works within a single Streamlit session only — resets on app restart
- No Redis yet — session state in Streamlit memory only
- `trips` collection does not exist in MongoDB yet — gets created on first insert
- MegaDelegateAI extraction has not started — intentionally deferred
- Mean Mini useful references: dailyPlan structure, deterministic duration parsing, TripAnalyzer concept. Everything else irrelevant.

---

## Constraints

- 8-12 hours per week due to MCL internship
- Free tier only — no paid API spend
- MegaDelegateAI allowed to remain incomplete at 3-4 month mark
