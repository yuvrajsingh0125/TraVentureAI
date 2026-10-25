# TraVentureAI

> An AI-powered travel assistant built as a conversational trip planner on top of a reusable agent core.

---

## What This Repository Is

TraVentureAI is the working repository for the Traventure travel assistant project. The goal is to provide travelers with an intelligent conversational assistant that helps with trip planning, structured itineraries, places discovery, maps, weather, and travel workflows.

The repository has transitioned from an early task-automation prototype to the active Traventure travel architecture. The travel data model is locked, MongoDB trip persistence is active, and the core agentic tool-execution loop is running with Google AI Studio's Gemini model.

---

## Current Implementation Status

- **Agentic Tool Loop:** Two-way conversational agent loop using Chat Completions API with tool calling (`tool_calls` dispatch, `tool_call_id` result feedback, and recursive LLM response).
- **Dynamic Tool Registry:** Registry in `ai_agent.py` mapping tool schemas to python functions.
- **Active Travel Tools:**
  - `outer_trip`: Registered travel tool that captures trip parameters (`destination`, `duration`, `budget`, `dates`), inserts the trip shell into MongoDB, and triggers itinerary generation.
  - `generate_itinerary`: Chained internal generator that prompts the LLM for a structured, day-by-day itinerary (`activities` and `stops`) and persists `tripPlan` directly into the trip document.
  - `get_itinerary`: Registered travel tool that retrieves existing trip itineraries by destination and title, returning channel-agnostic plain structured text with multi-trip disambiguation and stringified `Trip ID` output.
  - `update_itinerary`: Registered travel tool that performs atomic updates on MongoDB itineraries (`add`, `remove`, `modify` targeting day-level activities/stops via array indices and positional `$[elem]` filters, and `update_field` for top-level fields with safe type conversion).
  - `find_places`: Registered travel tool wrapping Google Places API (New) Text Search for attractions, landmarks, and sights.
  - `find_hotels`: Registered travel tool searching for accommodations and resorts with real ratings, review counts, price levels, and map links.
  - `find_restaurants`: Registered travel tool searching for dining options and cafes with optional cuisine filtering.
  - `find_nearby`: Registered travel tool for location-based search using Google Places API (New) Nearby Search around GPS coordinates.
  - `get_directions`: Registered travel tool calculating travel distance, duration, and route between points via Google Routes API (New).
- **Provider Abstraction Layer:** `providers/maps.py` isolates all external HTTP requests and field masks to Google Places & Routes APIs behind clean Python interfaces.
- **Database Architecture:** MongoDB Atlas database `traventureai`, collection `trips`, with direct collection access and Atlas SRV DNS fixes.
- **UI:** Streamlit chat interface with full conversation history and filtered rendering.
- **Legacy Cleanup:** Outbound calling pipeline (`caller_agent.py`, `execute_calls.py`) stubbed out to keep the focus on travel workflows.

### Main Entry Points

- [app.py](file:///mnt/Data/1YUVRAJ/program/project/TraVentureAI/app.py) — Streamlit entry point and navigation
- [ai_agent.py](file:///mnt/Data/1YUVRAJ/program/project/TraVentureAI/ai_agent.py) — Agent loop, tool registry, `outer_trip`, `get_itinerary`, `generate_itinerary`
- [databases.py](file:///mnt/Data/1YUVRAJ/program/project/TraVentureAI/databases.py) — MongoDB Atlas connection and `traventureai` database reference
- [pages/save_tasks.py](file:///mnt/Data/1YUVRAJ/program/project/TraVentureAI/pages/save_tasks.py) — Interactive chat UI for travel planning
- [pages/dashboard.py](file:///mnt/Data/1YUVRAJ/program/project/TraVentureAI/pages/dashboard.py) — Dashboard view

---

## Trip Data Model

```text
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

---

## Planned Architecture

```mermaid
flowchart TD
    User --> Traventure
    Traventure --> AgentCore

    AgentCore --> ToolRegistry
    AgentCore --> Memory
    AgentCore --> LLM[Gemini 3.1 Flash-Lite]

    Traventure --> TravelTools[Travel Tools]
    TravelTools --> MongoDB[(MongoDB Atlas: trips)]
    TravelTools --> TravelProviders[Future Travel Providers]
    TravelProviders --> Maps
    TravelProviders --> Weather
```

---

## Tech Stack

- **Python 3.14**
- **Streamlit**
- **MongoDB Atlas** (database: `traventureai`, collection: `trips`)
- **LLM Provider:** Google AI Studio (`gemini-3.1-flash-lite` via OpenAI-compatible endpoint)
- **python-dotenv**, **dnspython**, **openai**

---

## Local Setup

1. Create and activate a Python virtual environment.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Set up environment variables in `.env`:
   ```env
   GEMINI_API_KEY=your_gemini_api_key
   MONGODB_USERNAME=your_mongodb_username
   MONGODB_PASSWORD=your_mongodb_password
   MONGODB_CLUSTER=your_mongodb_cluster_url
   ```
4. Run the Streamlit application:
   ```bash
   streamlit run app.py
   ```

---

## Project Documents

- [Context Handoff](file:///mnt/Data/1YUVRAJ/program/project/TraVentureAI/docs/CONTEXT_HANDOFF.md)
- [Traventure Project Plan](file:///mnt/Data/1YUVRAJ/program/project/TraVentureAI/docs/Traventure_Project_Plan.md)
- [Project Analysis Report](file:///mnt/Data/1YUVRAJ/program/project/TraVentureAI/docs/PROJECT_ANALYSIS_REPORT.md)