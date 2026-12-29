# TraVentureAI — Project Plan

## Overview

**TraVentureAI** is an AI-powered conversational travel planner and on-trip **Mobile Travel Buddy PWA** built around a Python agent core (`ai_agent.py`), FastAPI API gateway (`backend/main.py`), MongoDB Atlas persistence (`databases.py`), and a React 19 / Vite / Leaflet frontend (`frontend/`).

The original **Mean Mini** project served as the initial travel domain reference for itinerary structure and capabilities. Standalone **TraVentureAI** implements the full stack independently in Python + React without making `mean_mini` a runtime dependency.

---

## Implemented Architecture (`master`)

```mermaid
flowchart TD
    User["Traveler (Desktop / Mobile PWA)"] -->|"HTTPS + HttpOnly Refresh Cookie"| FE["React 19 PWA (frontend/)"]
    FE -.->|"Static App Shell"| SW["Service Worker (traventure-shell-v1)"]
    FE -->|"Bearer JWT + /api/*"| API["FastAPI Gateway (backend/main.py)"]

    API -->|"Depends(get_current_user)"| Auth["backend/auth.py"]
    API --> Agent["ai_agent.py (Gemini Tool Loop)"]
    API --> Weather["providers/weather.py"]
    Agent --> Maps["providers/maps.py (Places & Routes)"]
    Agent --> Weather
    API --> DB["MongoDB Atlas (traventureai)"]
```

### Completed Core Capabilities
- **Authentication & Strict Isolation**: User registration, login, `scrypt` password hashing, short-lived memory HS256 JWT tokens, rotating `HttpOnly` refresh cookies (`/api/auth/*`), and strict `user_id` scoping across trips, sessions, geocode, and AI tools.
- **Trip & Itinerary Lifecycle**: Conversational creation (`outer_trip` + spatial clustering in `generate_itinerary`), retrieval (`get_itinerary`), and atomic edits (`update_itinerary`, UI editing via `PATCH /api/trips/{trip_id}/plan`), plus stay hubs (`recommendedStays`), `diningOptions`, and `budgetBreakdown`.
- **Maps & Location Discovery (`providers/maps.py` & `/api/geocode`)**: Place search (`find_places`), accommodations (`find_hotels`), restaurants (`find_restaurants`), nearby lookup (`find_nearby`), place details (`get_place_details`), user-shared location (`get_current_location`), transit routing (`get_directions`), and Leaflet map plotting backed by MongoDB `geocode_cache`.
- **Live Weather Workflows (`providers/weather.py` & `/api/providers/weather`)**: Current conditions and multi-day forecasts available to the agent (`get_weather`) and via 1-tap `WeatherQuickCheck` in the web/mobile UI.
- **Mobile Travel Buddy PWA (`frontend/`)**: Web App Manifest (`manifest.webmanifest`), custom compass/PNG icons, static-only Service Worker (`traventure-shell-v1`), offline indicator banner, optional `beforeinstallprompt` install trigger, `< 768px` 4-tab bottom navigation (`Itinerary`, `Map`, `Chat`, `Weather`), and slide-over `SessionsSidebar` drawer.

---

## Remaining Roadmap & Future Expansion

### Operational & Optional Items
- **HTTPS Hosting Configuration**: Deploy the multi-stage [`Dockerfile`](../Dockerfile) onto an HTTPS PaaS host (`Render`, `Railway`, `Cloud Run`, `Fly.io`) or Nginx VPS with `AUTH_COOKIE_SECURE=true`, `ALLOWED_ORIGINS`, `JWT_SECRET`, and MongoDB Atlas allowlist (see [`docs/standalone_pwa_deploy.md`](./standalone_pwa_deploy.md)).
- **User-Scoped Offline Itinerary Snapshot**: Implemented in `frontend/src/App.tsx` + `ItineraryPanel.tsx` (`traventure_trips:${userId}` / `traventure_trip_details:${userId}` wiped cleanly on sign-out, keeping Service Worker `/api/*` strictly network-only).
- **Clean Architecture Boundary with `mean_mini`**: Keep standalone `TraVentureAI` decoupled while selectively planning future capability alignment (stay clustering, dining zones, weather, mapping).

### Longer-Term Product Extensions
- **Permissions & High-Impact Confirmation**: Explicit confirmation gates before any external booking or financially consequential action.
- **Additional Channels & Real-Time APIs**: Voice/WhatsApp adapters, booking/flight/hotel availability APIs, push/trip reminders, and specialized travel RAG knowledge bases.

---

## Architecture Principles

1. **Provider Abstraction**: External HTTP/API details stay isolated in `providers/maps.py` and `providers/weather.py` behind clean Python interfaces.
2. **Security Fail-Closed**: Protected API routes and AI agent tools never fall back to a shared `"default"` user; auth fails closed if `JWT_SECRET` is unset or invalid.
3. **Cache Isolation**: Static PWA assets live in `traventure-shell-v1`, while `/api/*` data remains network-only and client caches wipe on sign-out.
4. **Repo Independence**: Standalone `TraVentureAI` and `mean_mini` operate without brittle runtime/iframe/proxy coupling.
