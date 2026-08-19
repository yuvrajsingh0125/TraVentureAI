# TraVentureAI

> A travel-focused AI assistant project that is being built as a real application on top of a reusable agent core.

---

## What This Repository Is

TraVentureAI is the working repository for the Traventure project plan. The long-term goal is to deliver a travel assistant that can help with trip planning, itineraries, maps, weather, location-aware recommendations, and communication workflows.

At the moment, the codebase is still centered on a task delegation and outbound-call workflow. That is the current implementation surface, and the travel domain described in the project plan has not yet been fully implemented.

---

## Current Implementation

- Streamlit app with page navigation
- Task capture through a chat-style interface
- MongoDB-backed CRUD for tasks and contacts
- Task execution pipeline for outbound calls
- ElevenLabs outbound call integration
- Dashboard for checking conversation and task status

### Main entry points

- [app.py](app.py)
- [ai_agent.py](ai_agent.py)
- [caller_agent.py](caller_agent.py)
- [pages/save_tasks.py](pages/save_tasks.py)
- [pages/dashboard.py](pages/dashboard.py)
- [pages/execute_calls.py](pages/execute_calls.py)

---

## Traventure Direction

The project plan defines Traventure as a travel assistant built on a loosely coupled MegaDelegateAI core. The key product goals are:

- Create and manage trips
- Build and update itineraries conversationally
- Find places, hotels, and restaurants
- Get directions, weather, and location-aware suggestions
- Keep trip context across a conversation
- Support voice and communication channels later

The plan also treats maps and provider abstractions as major architecture pieces rather than simple UI integrations.

---

## Planned Architecture

```mermaid
flowchart TD
    User --> Traventure
    Traventure --> MegaDelegateAI

    MegaDelegateAI --> ToolRuntime
    MegaDelegateAI --> Memory
    MegaDelegateAI --> LLM
    MegaDelegateAI --> Channels

    Traventure --> TravelTools
    TravelTools --> TravelProviders
    TravelProviders --> Maps
    TravelProviders --> Weather
    TravelProviders --> OtherTravelAPIs
```

---

## Tech Stack

- Python
- Streamlit
- MongoDB
- OpenAI-compatible APIs through OpenRouter
- ElevenLabs
- python-dotenv

---

## Local Setup

1. Create and activate a Python environment.
2. Install dependencies from [requirements.txt](requirements.txt).
3. Add the required environment variables for OpenRouter, MongoDB, and ElevenLabs.
4. Run the Streamlit app from the project root.

Example environment variables:

- `OPENROUTER_API_KEY`
- `ELEVENLABS_API_KEY`
- `ELEVENLABS_AGENT_ID`
- `ELEVENLABS_PHONE_NUMBER_ID`
- `MONGODB_USERNAME`
- `MONGODB_PASSWORD`
- `MONGODB_CLUSTER`

---

## Project Documents

- [Traventure Project Plan](Traventure_Project_Plan.md)
- [Project Analysis Report](PROJECT_ANALYSIS_REPORT.md)
- [Context Handoff](CONTEXT_HANDOFF.md)

---

## Notes

The repository name and current implementation are still aligned with the earlier task/call automation prototype, while the project plan now defines the travel-assistant direction. The documentation in this repository now reflects that transition so future work can move toward the Traventure architecture without losing the current baseline.