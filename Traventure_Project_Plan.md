# Traventure — Project Plan

## Overview
Traventure is the first concrete application that will be built on top of DelegateAI.

It is a travel-focused AI assistant designed to help a traveler throughout a trip through chat and, eventually, voice/communication channels.

The goal is to reuse the existing travel application, **Mean Mini**, rather than rebuild its travel functionality from scratch.

## Relationship With DelegateAI
```mermaid
flowchart TD
    User --> Traventure
    Traventure --> DelegateAI
    DelegateAI --> TravelTools
    TravelTools --> MeanMini
    TravelTools --> ExternalTravelAPIs
    DelegateAI --> Redis
    DelegateAI --> MongoDB
```

**DelegateAI = reusable agent engine**

**Traventure = travel-specific application built using that engine**

## What We Already Have

### DelegateAI Side
- Streamlit application structure
- MongoDB CRUD foundation
- Function/tool calling
- Basic chat history
- Multi-page navigation
- Database helper
- LLM integration

### Mean Mini / Travel Side
The existing travel application provides the starting point for travel-specific functionality, particularly itinerary-related logic and travel information.

The exact integration boundary will be determined while implementing the first version rather than duplicating existing travel logic unnecessarily.

## What Traventure Should Achieve
The user should be able to interact with the travel assistant conversationally and progressively build and manage a trip.

Examples:
- Create an itinerary
- Modify an itinerary
- Ask for places to visit
- Ask for recommendations
- Keep track of the trip
- Ask questions about the current trip
- Get location-aware suggestions
- Eventually communicate through voice
- Eventually allow the agent to perform actions such as contacting hotels or travel services

## Conversation & Memory
A traveler should not have to repeat the entire trip context every time.

Example:
> User: I'm going to Delhi for three days.

Later:
> User: Add a museum on the second day.

The agent should understand what "the second day" refers to.

### Planned Approach
- LangChain for agent/conversation infrastructure where useful
- Redis for active session memory and fast context
- MongoDB for persistent application data/history
- Conversation manager to decide what context is passed to the LLM

The exact memory strategy will evolve as the system is implemented.

## Travel Tools
Initial tools may include:
- `create_itinerary`
- `update_itinerary`
- `get_itinerary`
- `find_places`
- `find_hotels`
- `find_restaurants`
- `get_directions`
- `get_current_location`
- `weather`
- `save_trip`

These are examples and can change as the application develops.

## Communication & Voice
The same Traventure agent should eventually be accessible through multiple channels:
- Web/Streamlit chat
- Voice
- WhatsApp

Technologies to explore:
- ElevenLabs
- Dograh
- WhatsApp Business API

The channel should not contain the travel logic itself. It should pass the conversation into the same underlying DelegateAI agent.

## Example Future Flow
```mermaid
sequenceDiagram
    participant U as Traveler
    participant T as Traventure
    participant D as DelegateAI
    participant R as Redis
    participant M as Mean Mini
    participant API as Travel APIs

    U->>T: Create a 3-day trip
    T->>D: User request
    D->>R: Retrieve conversation context
    R-->>D: Trip context
    D->>M: Use itinerary logic
    M-->>D: Itinerary data
    D->>API: Fetch relevant travel information
    API-->>D: Results
    D->>R: Store conversation state
    D-->>T: Itinerary response
    T-->>U: Present itinerary
```

## One-Month Project Goal
Traventure should become a working demonstration application that shows:
1. AI-powered travel conversation
2. Context-aware trip assistance
3. Itinerary creation and modification
4. Travel recommendations
5. Persistent/session conversation memory
6. Reuse of existing Mean Mini functionality
7. A reusable DelegateAI architecture underneath

The first version does not need every planned integration. The priority is a coherent working product.

## Future Expansion
- Voice interaction
- Location-aware assistance
- Notifications/reminders
- WhatsApp
- Hotel/restaurant communication
- Booking-related workflows
- More advanced travel APIs
- RAG for niche travel/domain knowledge

## Architecture Principle
Traventure should **consume DelegateAI**, not modify its core architecture for every travel feature.

Whenever a feature is travel-specific, prefer implementing it as a tool or integration.

Whenever a feature is useful to many future agents, consider implementing it in DelegateAI's core.

That distinction is the main architectural rule for keeping the project reusable.
