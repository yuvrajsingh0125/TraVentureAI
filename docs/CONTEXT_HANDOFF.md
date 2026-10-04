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
- It inserts the trip document into MongoDB, then calls `generate_itinerary` internally
- `generate_itinerary` calls the LLM with a structured prompt, parses the JSON response, updates the trip document with `tripPlan`
- Schema: Required: `destination`, `duration`. Optional: `start_date`, `end_date`, `budget`, `title`, `description`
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

## Next Session — Start Here

### Immediate Task: Write `get_itinerary`

**Parameters the LLM passes:**
- `destination` — required. This is how users naturally identify their trip. Users will never have a `trip_id`.
- `title` — optional. Used to disambiguate if the user has multiple trips to the same destination.

**Logic:**
- Query `db['trips']` by `destination` (case-insensitive)
- If `title` also provided, narrow by title
- Return the trip document's `tripPlan` formatted as readable text for the LLM to present to the user

**Decision to make before writing:**
What happens if the user has two trips to the same destination and no title is given?
Options: return the most recent one, return all of them, or ask the user to clarify.
Decide this before writing the function — it affects the query and return logic.

**After `get_itinerary`:**
- `update_itinerary` tool
- Then maps/places integration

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
