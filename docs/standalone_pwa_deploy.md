# TraVentureAI Standalone PWA — Local Smoke Test & Deployment Guide

This guide covers running standalone **TraVentureAI** (`master` / standalone PWA build) locally with authentication and Service Worker checks, and deploying `frontend/dist/` + FastAPI behind an HTTPS reverse proxy.

---

## 1. Environment Setup

1. Ensure `.env` exists in the repository root (see [`.env.example`](../.env.example); `.env` is gitignored):
   ```bash
   python3 -c "import secrets; print(secrets.token_hex(32))"
   ```
   Set `JWT_SECRET` in `.env` — backend auth endpoints and `Depends(get_current_user)` fail closed when `JWT_SECRET` is empty or missing.
2. Required provider/database variables in `.env`:
   - `MONGO_URI` (or `MONGODB_USERNAME`, `MONGODB_PASSWORD`, `MONGODB_CLUSTER`) and `MONGO_DB_NAME` (defaults to `traventureai`)
   - `GEMINI_API_KEY` (and optional `OPENROUTER_API_KEY`)
   - `MAPS_DEMO` (Google Places/Routes key)
   - `OPENWEATHER_API_KEY` (optional; `providers/weather.py` falls back to Open-Meteo)

---

## 2. Local Testing (`uvicorn` + Vite)

### A. Development Mode (Hot Reload + `/api` Proxy)
In dev mode (`vite`), `/api/*` requests are proxied to `http://127.0.0.1:8000` by `frontend/vite.config.ts`. Note that Service Worker registration (`/sw.js`) only runs in production builds (`import.meta.env.PROD`).

```bash
# Terminal 1 — Backend (in TraVentureAI/)
AUTH_COOKIE_SECURE=false .linuxenv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend Dev Server (in TraVentureAI/frontend/)
npm run dev
```

Open `http://localhost:5173`.

### B. Production Build + `vite preview` (Service Worker & PWA Check)
`vite.config.ts` only configures `/api` proxying for `vite dev`, not `vite preview`. When testing the production bundle locally with `vite preview` (`http://localhost:4173`), point the build at `http://localhost:8000` and serve both on the `localhost` hostname so the `SameSite=lax` `HttpOnly` refresh cookie (`/api/auth`) works reliably (`localhost` and `127.0.0.1` are treated as different sites for cookies):

```bash
# Terminal 1 — Backend on localhost:8000
AUTH_COOKIE_SECURE=false .linuxenv/bin/uvicorn backend.main:app --host localhost --port 8000

# Terminal 2 — Production Frontend Preview on localhost:4173
cd frontend
VITE_API_BASE_URL=http://localhost:8000 npm run build
npm run preview -- --host localhost --port 4173
```

Open `http://localhost:4173` in Chrome/Chromium.

### C. Multi-User Isolation Smoke Check
1. Register **Account A**, create a chat/itinerary, test **Weather**, and verify trips/sessions load.
2. Click **Sign Out** — verify in-memory token, local caches, and displayed workspace state clear immediately.
3. Register or sign in as **Account B** — verify Account A's trips, sessions, and active itinerary are inaccessible.

---

## 3. Chrome DevTools PWA & Mobile Verification

1. **Mobile Viewport (`390x844`)**:
   - Open DevTools -> Toggle Device Toolbar -> `390x844`.
   - Confirm single-tap bottom navigation toggles cleanly between **Itinerary**, **Map**, **Chat**, and **Weather**.
   - Confirm the sessions button opens `SessionsSidebar` as a slide-over drawer (`Escape` or backdrop click closes it).
   - Run a **Weather** destination quick-check.
2. **Manifest & Icons (`Application -> Manifest`)**:
   - Confirm `/manifest.webmanifest` loads with `display: standalone`, `theme_color: #1c1917`, `background_color: #f5f5f4`, `192x192`, `512x512`, and `512x512` maskable icons.
3. **Service Worker & Cache Boundary (`Application -> Service Workers` & `Cache Storage`)**:
   - Confirm `/sw.js` activates cleanly (`traventure-shell-v1`).
   - Confirm `Cache Storage` contains only `/` / `/index.html`, `/manifest.webmanifest`, icons, and `/assets/*`, and **zero** `/api/*` entries (auth, trips, sessions, geocode, and weather stay strictly network-only).
4. **Offline & Installability**:
   - Set **Network -> Offline**: confirm the offline banner appears cleanly, app shell reloads from cache, and Weather/API calls surface graceful offline errors without crashing.
   - Return online on HTTPS (or `http://localhost`): verify installability criteria pass and the optional **Install** button triggers when `beforeinstallprompt` fires.

---

## 4. Production HTTPS Deployment

PWA installability and production Service Worker registration require **HTTPS**.

### Option A: Single-Container Multi-Stage Docker (Recommended for PaaS)
The root [`Dockerfile`](../Dockerfile) builds `frontend/dist` with Node (`VITE_API_BASE_URL` unset) and serves both the PWA shell and `/api/*` from FastAPI (`uvicorn --port ${PORT:-8000} --proxy-headers`, with `Cache-Control: no-cache` on `/sw.js`). On HTTPS-terminating hosts (Render, Railway, Fly.io, Cloud Run):

- Set production backend environment variables:
  - `JWT_SECRET=<strong-random-32+-bytes>`
  - `AUTH_COOKIE_SECURE=true`
  - `ALLOWED_ORIGINS=https://your-domain.example`
  - `MONGO_URI` (or `MONGODB_*`) and provider keys (`GEMINI_API_KEY`, `MAPS_DEMO`, optional `OPENWEATHER_API_KEY`)

```bash
docker build -t traventureai .
docker run --env-file .env -e AUTH_COOKIE_SECURE=true -p 8000:8000 traventureai
```

### Option B: Nginx HTTPS Reverse Proxy (Bare VPS)
- Build the frontend cleanly without a hardcoded API host:
  ```bash
  cd frontend && npm ci && npm run build
  ```
- Example **Nginx** site config:
  ```nginx
  server {
      listen 443 ssl http2;
      server_name your-domain.example;

      # TLS certificate directives here...

      root /path/to/TraVentureAI/frontend/dist;
      index index.html;

      # Proxy API + auth cookies to FastAPI
      location /api/ {
          proxy_pass http://127.0.0.1:8000;
          proxy_http_version 1.1;
          proxy_set_header Host $host;
          proxy_set_header X-Real-IP $remote_addr;
          proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
          proxy_set_header X-Forwarded-Proto $scheme;
          proxy_read_timeout 180s;
      }

      # Ensure Service Worker updates are fetched immediately
      location = /sw.js {
          add_header Cache-Control "no-cache, no-store, must-revalidate";
          try_files $uri =404;
      }

      # Immutable hashed Vite assets
      location /assets/ {
          add_header Cache-Control "public, max-age=31536000, immutable";
          try_files $uri =404;
      }

      # SPA fallback for standalone PWA launch/navigation
      location / {
          try_files $uri $uri/ /index.html;
      }
  }
  ```
