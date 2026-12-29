# TraVentureAI

> Autonomous AI travel planner and Mobile Travel Buddy PWA — built with FastAPI, Gemini function-calling, Google Places/Routes, OpenWeather/Open-Meteo, MongoDB Atlas, and React 19.

---

## Overview

**TraVentureAI** provides end-to-end conversational trip planning, day-by-day spatial itinerary generation, stay hub clustering, dining recommendations, interactive Leaflet mapping, live destination weather quick-checks, and mobile-first PWA ergonomics with strict multi-user account isolation.

---

## Architecture

```mermaid
flowchart TD
    User["Mobile / Desktop PWA (React 19 + Vite)"] -->|"HTTPS /api/* + HttpOnly Cookie"| API["FastAPI Gateway (backend/main.py)"]
    User -.->|"Static App Shell Only"| SW["Service Worker (traventure-shell-v1)"]

    API -->|"Depends(get_current_user)"| Auth["backend/auth.py (scrypt + HS256 JWT)"]
    API --> Routers["Routers: auth, chat, trips, sessions, geocode, providers"]
    Routers --> Agent["AI Agent Core (ai_agent.py)"]
    Routers --> DB["MongoDB Atlas (traventureai)"]

    Agent -->|"11 Registered Tools"| Maps["providers/maps.py (Google Places & Routes)"]
    Agent --> Weather["providers/weather.py (OpenWeather + Open-Meteo)"]
    Routers --> Weather
```

### Core Components

- **Backend API (`backend/main.py` & `backend/routers/`)**:
  - `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/refresh`, `POST /api/auth/logout`, `GET /api/auth/me` ([`backend/routers/auth.py`](backend/routers/auth.py)) — `scrypt` password hashing, short-lived in-memory HS256 JWT access tokens, and rotating `HttpOnly` (`SameSite=lax`) refresh cookies with reuse detection. Fails closed if `JWT_SECRET` is missing/empty.
  - `POST /api/chat` ([`backend/routers/chat.py`](backend/routers/chat.py)) — authenticated conversational turn bound to `auth.user_id`.
  - `GET /api/trips`, `GET /api/trips/{trip_id}`, `PATCH /api/trips/{trip_id}/plan`, `DELETE /api/trips/{trip_id}` ([`backend/routers/trips.py`](backend/routers/trips.py)) — strict `user_id` ownership isolation.
  - `GET /api/sessions`, `GET /api/sessions/{session_id}`, `POST /api/sessions`, `DELETE /api/sessions/{session_id}` ([`backend/routers/sessions.py`](backend/routers/sessions.py)) — user-scoped persistent chat sessions.
  - `GET /api/geocode`, `POST /api/geocode/batch` ([`backend/routers/geocode.py`](backend/routers/geocode.py)) — region-validated geocoding with persistent MongoDB cache (`geocode_cache`) and authenticated trip coordinate write-back.
  - `GET /api/providers/weather` ([`backend/routers/providers.py`](backend/routers/providers.py)) — authenticated live current weather + multi-day forecast endpoint backed by [`providers/weather.py`](providers/weather.py).
  - `GET /health` ([`backend/main.py`](backend/main.py)) — health probe; FastAPI `lifespan` pings MongoDB, creates indexes, closes `mongo_client` cleanly on shutdown, and serves `frontend/dist/` PWA/SPA assets (with `no-cache` on `/sw.js`) when present without shadowing `/api/*`.
- **Agent Tool Registry (`ai_agent.py` — 11 tools)**:
  - Trip management: `outer_trip`, `get_itinerary`, `update_itinerary` (plus internal spatial clustering & budget/stay/dining generation via `generate_itinerary`), scoped to the authenticated user context with anti-spoofing guards.
  - Places & routing (`providers/maps.py`): `find_places`, `find_hotels`, `find_restaurants`, `find_nearby`, `get_place_details`, `get_current_location`, `get_directions`.
  - Weather (`providers/weather.py`): `get_weather`.
- **Database (`databases.py`, default DB `traventureai`)**:
  - Collections: `users`, `refresh_tokens` (TTL-indexed), `trips`, `sessions`, and `geocode_cache`.
- **Frontend Mobile Travel Buddy PWA (`frontend/`)**:
  - React 19, TypeScript, Vite 8, Tailwind CSS v4, Leaflet.
  - Token refresh in memory + user-scoped `localStorage` keys (sessions + read-only offline trip snapshots) + full client cache/state teardown on sign-out.
  - Standalone `manifest.webmanifest`, bespoke compass `favicon.svg`, `192x192` / `512x512` / maskable PNG icons, static-only versioned Service Worker (`traventure-shell-v1`, network-only for `/api/*`), offline/poor-signal banner, `beforeinstallprompt` install button, `< 768px` bottom navigation (`Itinerary`, `Map`, `Chat`, `Weather`), slide-over `SessionsSidebar` drawer, and live `WeatherQuickCheck`.

---

## Trip Data Model

```text
trip
  user_id, title, destination, origin, start_date, end_date,
  duration, budget, budgetBreakdown,
  description, tripSummary,
  recommendedStays, diningOptions,
  status, created_at

  tripPlan: [
    day
      dayNumber, dayType, title
      activities: [ { place, time, type, reason, lat, lng } ]
      stops: [ { place, time, type, lat, lng } ]
  ]
```

---

## Local Setup & Running

### 1. Environment Variables

Copy [`.env.example`](.env.example) to `.env` (gitignored) and populate credentials:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Key variables (see [`.env.example`](.env.example) for the complete list):
- `JWT_SECRET` *(required — auth fails closed when empty)*
- `AUTH_COOKIE_SECURE=false` *(local HTTP only; set `true` in HTTPS production)*
- `MONGO_URI` (or `MONGODB_USERNAME`, `MONGODB_PASSWORD`, `MONGODB_CLUSTER`) and `MONGO_DB_NAME`
- `GEMINI_API_KEY`, `MAPS_DEMO`, and optional `OPENROUTER_API_KEY` / `OPENWEATHER_API_KEY`

### 2. Backend & Frontend (Development)

```bash
# Backend virtualenv
python3 -m venv .linuxenv
.linuxenv/bin/pip install -r requirements.txt

# Terminal 1 — FastAPI backend
.linuxenv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — Vite frontend dev server (/api proxied to :8000)
cd frontend
npm install
npm run dev
```

For production preview, PWA Service Worker testing, single-container [`Dockerfile`](Dockerfile) builds (`node:22-alpine` + `python:3.12-slim`), and HTTPS deployment notes, see [`docs/standalone_pwa_deploy.md`](docs/standalone_pwa_deploy.md).

---

## Testing & Verification

```bash
# Backend unit & API isolation suite
.linuxenv/bin/python -m unittest discover -s tests -p "test_*.py" -v

# Frontend lint + production TypeScript/Vite build
cd frontend && npm run lint && npm run build
```

---

## Documentation Index

- [`docs/Readme.md`](docs/Readme.md) — Documentation hub
- [`docs/standalone_pwa_deploy.md`](docs/standalone_pwa_deploy.md) — Local smoke-test & HTTPS PWA deployment guide
- [`frontend/README.md`](frontend/README.md) — React 19 Mobile Travel Buddy PWA architecture & scripts
- [`docs/CONTEXT_HANDOFF.md`](docs/CONTEXT_HANDOFF.md) — Engineering handoff & system internals
- [`docs/PROJECT_ANALYSIS_REPORT.md`](docs/PROJECT_ANALYSIS_REPORT.md) — Current system capabilities & remaining gaps
- [`docs/Traventure_Project_Plan.md`](docs/Traventure_Project_Plan.md) — Product roadmap & architectural principles
