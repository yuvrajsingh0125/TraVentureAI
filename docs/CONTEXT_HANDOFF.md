# Context Handoff

## Current State

The repository is transitioning from a generic task automation prototype to the Traventure travel assistant. The core agent loop has been refactored, conversation history is working end-to-end, and the LLM provider has been switched to Google AI Studio.

## What Was Done This Session

### Conversation History Fix (Completed)
- Switched from OpenAI Responses API (`openai_client.responses.create`) to Chat Completions API (`openai_client.chat.completions.create`)
- This was necessary because OpenRouter and most providers only support Chat Completions, not the Responses API
- Changed `st.session_state.messages` field from `text` to `content` to match the Chat Completions format
- Now passing the full `st.session_state.messages` list to `agentic_task()` instead of a single message dict
- Assistant responses are appended to `st.session_state.messages` so the LLM receives full conversation context on every call
- Verified working — LLM correctly recalls earlier messages in the same session

### Tool Definition Format Fix (Completed)
- Updated all four tool definitions from Responses API format to Chat Completions format
- Tools now correctly nest name, description, and parameters inside a `function` key

### Response Parsing Rewrite (Completed)
- Replaced the old output parsing logic (which used Responses API structure) with Chat Completions structure
- Now branches on `finish_reason`: `'stop'` for plain text, `'tool_calls'` for function dispatch
- Removed double `json.loads` bug on tool arguments

### LLM Provider Switch (Completed)
- Switched from Nemotron Nano via OpenRouter to Gemini 3.1 Flash-Lite via Google AI Studio
- `base_url`: `https://generativelanguage.googleapis.com/v1beta/openai/`
- `model`: `gemini-3.1-flash-lite`
- `api_key`: Google AI Studio key
- Response format, tool calling, and message structure are identical — no parsing changes needed
- Verified working

### Dead Code Cleanup (Completed)
- Removed dead commented-out code from the bottom of `ai_agent.py`

### Trip Data Model (Finalized and Locked)
- Decided to keep `tripPlan` nested inside the trip document — not a separate collection
- This is the correct MongoDB approach: related data that has no meaning without its parent belongs in the same document

```
trip
  title, destination, startDate, endDate,
  duration, budget, budgetBreakdown,
  description, tripSummary, status

  tripPlan: [
    day
      dayNumber, dayType
      activities: [ { place, time, type, reason } ]
      stops: [ { place, time, type } ]
  ]
```

- `activities` = things you do at a destination (museum, hike, market)
- `stops` = logistical waypoints between/around activities (meals, rest, transit)
- `budgetBreakdown` = object with transport, accommodation, food, activities, contingency
- Weather deferred — no weather API integrated yet, no field in schema
- TripAnalyzer and budgetBreakdown refinement deferred to a later stage
- MongoDB confirmed as correct DB — no switch to Supabase or Firebase

### Tool Registry (Completed)
- Moved registry into `ai_agent.py` — no separate file, no circular import
- Registry maps tool names to `{'function': fn, 'schema': schema}`
- `tools` list for LLM extracted dynamically: `for tool in registry: tools.append(registry[tool]['schema'])`
- Dispatch replaced if-chain with: `result = registry[function_name]['function'](arguments)`
- `result` appended directly to `response_messages` — no intermediate message dict
- `save_task` return value fixed from tuple to string using `+=` pattern

### create_trip Architecture (Decided)
- Flow: clarify → generate readable plan in chat → user approves → `create_trip` saves shell → `generate_itinerary` fills `dailyPlan`
- `create_trip` saves metadata only — no `dailyPlan` at creation time
- `generate_itinerary` is a separate tool, runs automatically after user confirms the plan
- `create_trip` parameters (from LLM): `destination`, `duration` OR `startDate`+`endDate`, `budget`, `travelStyle`, `category`, `title`, `description`
- Code adds automatically: `status='planning'`, `created_at=now()`, `tripPlan=[]`
- `budgetBreakdown` and `tripSummary` come after `dailyPlan` generation — not in `create_trip`

### Database (Decided)
- New MongoDB cluster for Traventure — separate from old tasks/contacts cluster
- Old `db_helper.select_collection('tasks')` at module level is not carried forward
- `DBHelper` collection selection needs to be handled per-tool, not at module level — to be solved when writing `create_trip`

## Known Remaining Issues

- Old task-based tool definitions still exist in registry — will be replaced when travel tools are added
- `DBHelper` collection selection at module level does not scale — needs per-tool collection switching, to be solved when writing `create_trip`

## LLM Provider

- Google AI Studio, Gemini 3.1 Flash-Lite
- `base_url`: `https://generativelanguage.googleapis.com/v1beta/openai/`
- `model`: `gemini-3.1-flash-lite`
- Free tier: 500 RPD, sufficient for active development

## Where To Start Next

1. Decide how `DBHelper` collection selection works across multiple collections — solve this before writing any travel tool
2. Write `create_trip` function and register it in `registry`
3. Write `generate_itinerary` tool — called automatically after user confirms plan
4. Write `get_itinerary` tool and register it
5. Write `update_itinerary` tool and register it

## Important Files

- [Traventure_Project_Plan.md](Traventure_Project_Plan.md)
- [MegaDelegateAI_Project_Plan.md](MegaDelegateAI_Project_Plan.md)
- [ai_agent.py](ai_agent.py)
- [databases.py](databases.py)
- [app.py](app.py)
- [pages/save_tasks.py](pages/save_tasks.py)
- [pages/dashboard.py](pages/dashboard.py)
- [pages/execute_calls.py](pages/execute_calls.py)

## Key Facts

- Conversation history works within a single Streamlit session only — resets on app restart
- No Redis yet — session state is stored in Streamlit memory only
- MongoDB collections currently include tasks and contacts — trips collection does not exist yet, will live in a new cluster
- Tool registry is implemented and working — travel tools are next
- MegaDelegateAI extraction has not started — framework-first approach explicitly avoided
- Mean Mini (now also called Traventure on the JS side) reviewed — useful domain references: dailyPlan structure, deterministic duration/scope parsing before handing to LLM, TripAnalyzer scoring concept. Everything else (roles, bookings, agencies, affiliate tracking) is irrelevant to the Python assistant.

## Architecture Principles (Do Not Violate)

- Travel tools belong in Traventure, not MegaDelegateAI
- Providers must stay behind abstractions — LLM should never know which external API implements a tool
- MegaDelegateAI must not depend on Traventure
- Do not build Redis or sliding window memory until full session history becomes a real problem
- `tripPlan` is nested inside the trip document — do not split into a separate collection

## Constraints

- 8-12 hours per week available due to internship at MCL
- Free tier only for now — no paid API spend
- MegaDelegateAI is allowed to remain incomplete at the 3-4 month mark
