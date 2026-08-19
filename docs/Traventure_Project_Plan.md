# Traventure — Project Plan

## Overview

Traventure is the first concrete application built on top of **MegaDelegateAI**.

It is a travel-focused AI assistant designed to help a traveler throughout a trip through conversational interaction and, eventually, voice and communication channels.

Traventure is intentionally being built as a real application **on top of a loosely coupled MegaDelegateAI core**. The project should simultaneously produce:
1. a working travel product, and
2. a real-world proving ground for the reusable MegaDelegateAI architecture.

The existing **Mean Mini** project is the original travel prototype and source of domain ideas, particularly itinerary functionality. It is **not intended to remain a runtime dependency of Traventure**. Useful travel concepts and behavior from Mean Mini will be understood and reimplemented in Python where appropriate.

## Relationship With MegaDelegateAI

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
    TravelTools --> PythonTravelDomain
```

**MegaDelegateAI = reusable agent engine**

**Traventure = travel-specific application/domain built using that engine**

The dependency direction is intentionally one-way:

```text
Traventure → MegaDelegateAI
```

MegaDelegateAI must not contain Traventure-specific logic or depend on Traventure.

## What We Already Have

### MegaDelegateAI Foundation
- Streamlit application structure
- MongoDB CRUD foundation
- Function/tool calling
- Basic chat history
- Multi-page navigation
- Database helper
- LLM integration through an OpenAI-compatible API

### Mean Mini / Travel Prototype

Mean Mini already demonstrates working itinerary concepts in the MEAN stack.

For Traventure, Mean Mini will primarily serve as:
- a reference implementation
- a source of domain concepts
- a source of proven itinerary behavior

Traventure will progressively implement the required travel domain in Python rather than making Mean Mini a permanent service dependency.

An API for Mean Mini is therefore **not required merely to connect the two projects**. If a specific reusable capability from Mean Mini is valuable, we can expose or migrate it deliberately rather than creating an unnecessary runtime coupling.

## What Traventure Should Achieve

The traveler should be able to interact naturally with the assistant and progressively build and manage a trip.

### Core capabilities
- Create a trip
- Create an itinerary
- Modify an itinerary conversationally
- Retrieve the current itinerary
- Add/remove/rearrange activities
- Ask questions about the current trip
- Ask for places to visit
- Find nearby places
- Find hotels
- Find restaurants
- Get directions
- Use current location
- Get weather information
- Receive context-aware recommendations
- Save and continue trips
- Maintain trip context throughout a conversation

Example:

> User: I'm going to Delhi for three days.

Later:

> User: Add a museum on the second day.

The agent should understand that "the second day" belongs to the active Delhi trip.

## Maps as a Major Travel Integration

Maps will be treated as a major travel capability rather than only a UI map.

The maps/provider layer should potentially support:
- Place search
- Nearby search
- Place details
- Hotel discovery
- Restaurant discovery
- Ratings/review information where the provider makes it available
- Website links where available
- Directions
- Routes
- Distance/travel-time information
- Location-aware discovery
- Search for places along a route where supported

This allows Traventure to use one strong provider for multiple travel workflows while keeping the provider hidden behind domain-specific tools.

For example:

```text
find_hotels()
    ↓
Travel provider abstraction
    ↓
Maps / dedicated hotel provider / future provider
```

The LLM should never need to know which external provider implements the tool.

If a dedicated hotel API is added later, the `find_hotels` tool interface should remain stable.

## Travel Tools

Initial tools may include:

- `create_trip`
- `create_itinerary`
- `update_itinerary`
- `get_itinerary`
- `save_trip`
- `find_places`
- `find_hotels`
- `find_restaurants`
- `get_place_details`
- `get_directions`
- `get_current_location`
- `weather`

These names and parameters may evolve.

The important architectural rule is that MegaDelegateAI executes generic tools, while Traventure defines the travel-specific parameters and logic.

For example:

```text
MegaDelegateAI
    ↓
tool execution interface
    ↓
Traventure: find_hotels(destination, dates, guests, preferences)
    ↓
provider abstraction
    ↓
Maps / hotel API
```

## Conversation, Memory & Trip State

A traveler should not have to repeat the entire trip context every time.

### Planned memory layers

```text
Conversation
    │
    ├── Redis → active session / short-term working context
    │
    └── MongoDB → persistent trip data / history
```

The active trip should be represented explicitly rather than relying only on raw chat history.

Possible active context:

```text
session
 ├── user_id
 ├── active_trip_id
 ├── current_day
 ├── destination
 ├── recent conversation
 └── temporary context
```

MegaDelegateAI owns the generic memory infrastructure.

Traventure owns the meaning of the trip data.

## Communication & Voice

The same Traventure agent should eventually be accessible through:
- Web/Streamlit chat
- Voice
- WhatsApp

The channel must not contain travel logic. It should pass messages/actions into the same underlying MegaDelegateAI agent.

### Calling

Calling is a Traventure capability and is **not a mandatory MegaDelegateAI deployment assumption**.

For an MVP, Traventure may use a common Traventure/business caller identity to prove the calling workflow.

For a production Traventure deployment, the architecture should support user-associated caller identities where technically and legally supported, so calls can remain associated with the correct user/account.

MegaDelegateAI should therefore expose a generic communication/voice abstraction rather than assuming a single global phone number.

Possible long-term architecture:

```text
Traventure
    ↓
call_business()
    ↓
MegaDelegateAI communication abstraction
    ↓
Telephony provider
    ↓
User-associated caller identity
    ↓
Hotel / restaurant / travel service
```

The exact provider, SIP/BYOC approach, verification requirements, and Indian carrier constraints will be evaluated before production use.

## Permissions & Human Approval

Traventure should distinguish between:
- informational actions
- low-risk actions
- external communication
- bookings or financially consequential actions

The agent should not silently perform high-impact actions.

A future approval flow may be:

```text
Agent wants action
       ↓
Permission / Approval layer
       ↓
Allow / Ask user / Deny
```

This capability can later become reusable MegaDelegateAI infrastructure.

## Example Future Flow

```mermaid
sequenceDiagram
    participant U as Traveler
    participant T as Traventure
    participant D as MegaDelegateAI
    participant R as Redis
    participant DB as MongoDB
    participant TD as TravelDomain
    participant API as TravelProviders

    U->>T: Create a 3-day trip
    T->>D: User request
    D->>R: Retrieve session context
    R-->>D: Active trip context
    D->>TD: Execute create_itinerary
    TD->>API: Fetch travel information
    API-->>TD: Results
    TD-->>D: Structured itinerary
    D->>DB: Persist trip/itinerary
    D->>R: Update active context
    D-->>T: Agent response
    T-->>U: Present itinerary
```

## One-Month Project Goal

Traventure should become a working demonstration application showing:

1. AI-powered travel conversation
2. Context-aware trip assistance
3. Trip and itinerary creation
4. Conversational itinerary modification
5. Travel recommendations
6. Maps-backed place/hotel/restaurant discovery
7. Directions/location/weather workflows
8. Persistent and session conversation/trip memory
9. Python implementation of the useful travel domain concepts proven in Mean Mini
10. A reusable MegaDelegateAI architecture underneath
11. A controlled first experiment with real-world communication/calling where practical

The first version does not need every planned integration.

The priority is a coherent product with a clean architecture.

## Future Expansion

- Voice interaction
- Location-aware assistance
- Notifications/reminders
- WhatsApp
- Hotel/restaurant communication
- Booking-related workflows
- More advanced travel APIs
- Production user-associated calling identities
- RAG for niche travel/domain knowledge
- More advanced permissions and approval workflows

## Architecture Principles

### 1. Traventure consumes MegaDelegateAI

Traventure may use and configure MegaDelegateAI capabilities, but MegaDelegateAI must not depend on Traventure.

### 2. Domain logic stays in Traventure

Travel concepts such as trips, itineraries, hotels, restaurants and travel recommendations belong to Traventure.

### 3. Generic capabilities stay in MegaDelegateAI

Conversation management, tool execution, memory infrastructure, communication abstractions, scheduling, permissions and other capabilities useful across applications should be candidates for the core.

### 4. Providers stay behind abstractions

Traventure tools should not expose provider-specific details to the LLM.

### 5. Mean Mini is a reference, not a required runtime dependency

The MEAN implementation helps us understand and reproduce the travel domain in Python without forcing a tight dependency between the projects.

This separation is the main architectural rule for keeping both projects reusable.

