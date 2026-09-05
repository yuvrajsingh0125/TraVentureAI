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
- Tool registry implemented in `ai_agent.py` as a dictionary mapping tool names to `{'function': fn, 'schema': schema}`
- Eliminates hardcoded `if/elif` tool dispatch chains in `agentic_task()` by dynamically calling `registry[function_name]['function'](arguments)`
- `tools` payload sent to LLM is dynamically generated from `registry[tool]['schema']`

## Known Remaining Issues

- `DBHelper` selects a collection at module level (`db_helper.select_collection('tasks')`) — this will not scale when multiple collections are needed for trips. To be revisited after travel tools are added
- Fix minor bug in `ai_agent.py` inside `agentic_task()` tool dispatch loop where `response_messages.append(...)` appends the string result from the registry tool call
- Old task-based tool definitions still exist — will be replaced when travel tools are added

## LLM Provider

- Google AI Studio, Gemini 3.1 Flash-Lite
- `base_url`: `https://generativelanguage.googleapis.com/v1beta/openai/`
- `model`: `gemini-3.1-flash-lite`
- Free tier: 500 RPD, sufficient for active development

## Where To Start Next

1. Build `create_trip` tool and register it in `registry`
2. Build `get_itinerary` tool and register it in `registry`
3. Build `update_itinerary` tool and register it in `registry`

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
- MongoDB collections currently include tasks and contacts — trips collection does not exist yet
- Travel assistant architecture does not exist in code yet — tool registry and first travel tools are next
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
