# TraVentureAI Frontend — Mobile Travel Buddy PWA

React 19 + TypeScript + Vite 8 + Tailwind CSS v4 frontend for standalone **TraVentureAI**.

---

## Features & Architecture

- **Authentication & Account Isolation ([`src/api.ts`](src/api.ts), [`src/components/AuthScreen.tsx`](src/components/AuthScreen.tsx), [`src/App.tsx`](src/App.tsx))**:
  - In-memory short-lived JWT access token (`Bearer`) paired with an `HttpOnly` rotating refresh cookie (`/api/auth/refresh`, `credentials: 'include'`).
  - Automatic single-flight refresh on `401` and forced sign-out callback on expired/revoked sessions.
  - Per-user namespaced `localStorage` keys (`traventure_sessions:${userId}`, `traventure_active_session:${userId}`, `traventure_trips:${userId}`, `traventure_trip_details:${userId}`) for offline read-only trip snapshots, `<AuthenticatedWorkspace key={user.id} />` remounting on user switches, and explicit cache/snapshot teardown (`clearClientGeoCache()`, `clearUserBrowserStorage()`) on sign-out.
- **PWA Shell & Caching Boundary ([`public/manifest.webmanifest`](public/manifest.webmanifest), [`public/sw.js`](public/sw.js), [`index.html`](index.html), [`src/main.tsx`](src/main.tsx))**:
  - Standalone Web App Manifest with bespoke compass [`favicon.svg`](public/favicon.svg) and PNG icons (`icon-192.png`, `icon-512.png`, `icon-maskable-512.png`), plus `theme-color`, Apple touch meta tags, and `viewport-fit=cover`.
  - Versioned Service Worker (`traventure-shell-v1`) registered only in production builds (`import.meta.env.PROD`).
  - Caches **only** static app-shell assets (`/`, `/index.html`, `/manifest.webmanifest`, icons, `/assets/*`). All `/api/*`, non-`GET`, `/sw.js`, and cross-origin requests stay **strictly network-only** so private user trip/session/auth/weather responses never persist across accounts.
  - Displays an offline/poor-signal banner on browser `online`/`offline` events and an optional **Install** button wired to `beforeinstallprompt`.
- **Mobile-First Ergonomics (`< 768px`)**:
  - One-tap bottom navigation between **Itinerary**, **Map**, **Chat**, and **Weather** (`WeatherQuickCheck`).
  - Slide-over drawer for [`SessionsSidebar`](src/components/SessionsSidebar.tsx) (`Escape` and backdrop dismissible) while keeping the split/focus multi-panel desktop layout intact.
  - Live [`WeatherQuickCheck`](src/components/WeatherQuickCheck.tsx) accessible on both mobile and desktop via `GET /api/providers/weather`, with graceful offline/error guards.
  - Interactive [`MapCanvas`](src/components/MapCanvas.tsx) (Leaflet) and editable [`ItineraryPanel`](src/components/ItineraryPanel.tsx) (`budgetBreakdown`, `recommendedStays`, `diningOptions`).

---

## Scripts

```bash
npm install      # Install dependencies
npm run dev      # Start Vite dev server on :5173 (proxies /api -> http://127.0.0.1:8000)
npm run lint     # Run ESLint (TypeScript + React 19 hooks + react-refresh rules)
npm run build    # Type-check (tsc -b) and build production bundle to dist/
npm run preview  # Serve dist/ locally on :4173
```

---

## API Origin & Local Preview Notes

- **Development (`npm run dev`)**: Leave `VITE_API_BASE_URL` unset. [`vite.config.ts`](vite.config.ts) proxies `/api/*` to `http://127.0.0.1:8000`.
- **Local Production Preview (`npm run preview`)**: `vite.config.ts` does not configure `/api` proxying for `vite preview`. Build with `VITE_API_BASE_URL=http://localhost:8000 npm run build` and run both `uvicorn` and `vite preview` on `localhost` so `SameSite=lax` cookies match sites. See [`../docs/standalone_pwa_deploy.md`](../docs/standalone_pwa_deploy.md).
- **Production Deployment**: Leave `VITE_API_BASE_URL` unset when serving `dist/` and `/api/*` from the same HTTPS reverse-proxy origin.
