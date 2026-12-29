# Context Handoff — TraVentureAI

## Current State

Standalone **TraVentureAI** (`master`) is a multi-user authenticated FastAPI + React 19 Mobile Travel Buddy PWA backed by MongoDB Atlas, Gemini function-calling (`ai_agent.py`), Google Places/Routes (`providers/maps.py`), and OpenWeather/Open-Meteo (`providers/weather.py`).

Completed standalone milestones merged into `master` (`PR #1`):
1. **Phase 1 — Baseline Refinement & Cleanup**: Removed legacy Streamlit and ElevenLabs artifacts (`app.py`, `caller_agent.py`, `contacts.json`, `pages/`), added FastAPI `lifespan` startup/index/shutdown management, refined weather/maps/geocode/stay/dining/budget reliability, and resolved React 19 ESLint issues.
2. **Phase 2 — Authentication & Strict Multi-User Isolation**: Replaced `"user_id": "default"` with fail-closed `scrypt` password hashing, HS256 JWT access tokens, rotating `HttpOnly` refresh cookies (`backend/auth.py`, `backend/routers/auth.py`), user-scoped queries across all backend routes and `ai_agent.py` tools, and client-side token/storage teardown on sign-out.
3. **Phase 3 — Mobile Travel Buddy PWA**: Added `manifest.webmanifest`, bespoke compass `favicon.svg` + `192x192` / `512x512` / maskable PNG icons, static-only Service Worker (`frontend/public/sw.js` with cache `traventure-shell-v1`), offline banner, `beforeinstallprompt` install button, `< 768px` bottom navigation + slide-over `SessionsSidebar` drawer, and authenticated `GET /api/providers/weather` (`backend/routers/providers.py` + `WeatherQuickCheck.tsx`).

---

## Backend Architecture

### Entry Point & Lifespan (`backend/main.py`)
- FastAPI `lifespan` pings MongoDB on startup, initializes indexes, and closes `mongo_client` cleanly on shutdown.
- `CORSMiddleware` allows `config.ALLOWED_ORIGINS` with `allow_credentials=True` for credentialed `HttpOnly` refresh cookies.
- Mounted routers:
  - `auth` (`/api/auth/*`): `POST /register`, `POST /login`, `POST /refresh`, `POST /logout`, `GET /me`
  - `chat` (`/api/chat`): `POST ""` (binds `_active_auth_context`, forwards optional shared location, returns assistant reply, `sessions`/`trips` updates, and `active_trip_id`)
  - `trips` (`/api/trips/*`): `GET ""`, `GET /{trip_id}`, `PATCH /{trip_id}/plan`, `DELETE /{trip_id}`
  - `sessions` (`/api/sessions/*`): `GET ""`, `GET /{session_id}`, `POST ""`, `DELETE /{session_id}`
  - `geocode` (`/api/geocode/*`): `GET ""`, `POST /batch`
  - `providers` (`/api/providers/*`): `GET /weather`
  - `GET /health`: service health probe

### Auth & Isolation Contract (`backend/auth.py`)
- **Password Hashing**: `scrypt` with random per-user salt and constant-time comparison.
- **Access Token**: Short-lived HS256 JWT (`JWT_ACCESS_EXPIRES_MINUTES`, default `15`), sent via `Authorization: Bearer <token>`. Kept only in JS memory in the browser.
- **Refresh Token**: Random opaque token hashed in MongoDB (`refresh_tokens` collection with TTL index on `expiresAt`), delivered as an `HttpOnly`, `SameSite=lax` cookie scoped to `path="/api/auth"`. Refresh requests rotate tokens and detect reuse.
- **Fail-Closed Verification**: `get_current_user` returns HTTP `401` if `JWT_SECRET` is unset/empty or if tokens are missing, expired, malformed, or wrong-typed.
- **Strict Ownership**:
  - Trips (`trips.user_id`), sessions (`sessions.userId`), geocode write-backs, and `ai_agent.py` tool calls (`outer_trip`, `get_itinerary`, `update_itinerary`) are strictly scoped by `auth.user_id` (`is_trip_owner`).
  - `_EDITABLE_TRIP_FIELDS` allowlist and explicit bounds checks guard `update_itinerary`; `get_itinerary` allowlists lookup keys (`trip_id`, `destination`, `title`) and escapes regex input.

### MongoDB Collections (`databases.py`)
Configured via `EFFECTIVE_MONGO_URI = MONGO_URI or MONGODB_URI` and database `MONGO_DB_NAME` (default `traventureai`):
- `users` (unique index on `email`)
- `refresh_tokens` (unique `tokenHash`, `userId`, TTL `expiresAt`)
- `trips` (compound index `("user_id", 1), ("created_at", -1)`)
- `sessions` (unique `id`, compound index `("userId", 1), ("updatedAt", -1)`)
- `geocode_cache` (unique `key`)

### AI Agent & Providers (`ai_agent.py`, `providers/`)
- **LLM Client (`config.py`)**: Google AI Studio Gemini OpenAI-compatible client (`GEMINI_API_KEY`).
- **Tool Registry (`ai_agent.py`)**: 11 tools registered in `registry`:
  - Trips: `outer_trip` (chains internal spatial clustering + stay/dining/budget generation in `generate_itinerary`), `get_itinerary`, `update_itinerary`
  - Maps (`providers/maps.py`): `find_places`, `find_hotels`, `find_restaurants`, `find_nearby`, `get_place_details`, `get_current_location`, `get_directions`
  - Weather (`providers/weather.py`): `get_weather`
- **Stay & Dining Modeling**: `recommendedStays` preserves honest `priceLevel`, ratings, review counts, and links (no fabricated nightly room rates). `budgetBreakdown` totals and weights are sanitized before persistence.

---

## Frontend PWA Architecture (`frontend/`)

- **Stack**: React 19, TypeScript 5.7, Vite 8, Tailwind CSS v4, Leaflet (`MapCanvas.tsx`), `lucide-react`, `react-markdown`.
- **Auth State (`src/api.ts`, `src/App.tsx`, `src/components/AuthScreen.tsx`)**:
  - Restores session via `/api/auth/refresh` on mount; retries once after single-flight refresh on `401`.
  - `<AuthenticatedWorkspace key={user.id} />` ensures clean React tree reset per user.
  - Sign-out revokes refresh cookie, clears in-memory access token, clears `clientCoordCache` / `inflightGeocodeBatch`, and removes user/legacy `localStorage` entries.
- **PWA & Offline Safety (`public/sw.js`, `public/manifest.webmanifest`, `src/main.tsx`)**:
  - Registered only in production builds (`import.meta.env.PROD`).
  - `traventure-shell-v1` cleans stale caches on `activate` and caches **only** static app-shell paths (`/`, `/index.html`, `/manifest.webmanifest`, icons) and Vite `/assets/*`.
  - All `/api/*`, non-`GET`, `/sw.js`, and cross-origin requests are strictly network-only so authenticated trip/session/weather data is never cached in Service Worker Cache Storage.
- **Mobile Ergonomics (`< 768px`)**:
  - Fixed bottom navigation (`Itinerary`, `Map`, `Chat`, `Weather`), slide-over `SessionsSidebar` drawer, `online`/`offline` banner, optional `beforeinstallprompt` install button, and `WeatherQuickCheck` component.

---

## Key Operational & Test Files

- [`backend/`](../backend): FastAPI app (`main.py`), `auth.py`, `schemas.py`, and `routers/{auth,chat,geocode,providers,sessions,trips}.py`
- [`providers/`](../providers): `maps.py`, `weather.py`
- [`tests/`](../tests):
  - `test_auth_isolation.py`, `test_providers_weather.py`, `test_phase1_refinements.py`
  - `test_trips_api.py`, `test_sessions_api.py`, `test_sessions_stress.py`
  - `test_geocode_api.py`, `test_planner_and_geocode.py`, `test_maps_tools.py`
  - `test_weather_unit.py`, `test_weather_stress.py`
- [`scripts/`](../scripts): `smoke_test_api.py`, `challenge_trips_deletion.py` (JWT-authenticated)
- [`docs/standalone_pwa_deploy.md`](./standalone_pwa_deploy.md): Smoke-test and production HTTPS reverse-proxy setup guide

---

## Deployment Readiness

1. Single-container [`Dockerfile`](../Dockerfile) builds `frontend/dist/` and runs `uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers`, serving both `/api/*` and PWA/SPA static assets (`Cache-Control: no-cache` on `/sw.js`) on one origin (see [`docs/standalone_pwa_deploy.md`](./standalone_pwa_deploy.md)).
2. Configure production secrets/env vars on the HTTPS PaaS/host: strong `JWT_SECRET`, `AUTH_COOKIE_SECURE=true`, production `ALLOWED_ORIGINS`, MongoDB Atlas URI/network allowlist, and provider keys (`GEMINI_API_KEY`, `MAPS_DEMO`, optional `OPENWEATHER_API_KEY`).
