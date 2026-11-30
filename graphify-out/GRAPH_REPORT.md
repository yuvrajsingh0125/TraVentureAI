# Graph Report - TraVentureAI  (2026-11-30)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 610 nodes · 1002 edges · 37 communities (12 shown, 25 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 31 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `015995bf`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- geocode.py
- ai_agent.py
- App.tsx
- test_maps_tools.py
- package.json
- TestSessionsAPI
- normalize_weather_code
- TestTripsAPIDelete
- TestAIAgentToolRegistryIntegration
- compilerOptions
- get_weather_forecast_text
- test_weather_unit.py
- compilerOptions
- TestGeocodeAPI
- TestSessionsBoundaryAdversarial
- get_weather
- devDependencies
- get_weather_data
- TestWeatherErrorHandling
- TestSessionNotFoundAndLifecycle
- TestMalformedQueries
- cleanup_test_sessions
- TestLiveWeatherRetrieval
- TestAtlasFixtureCleanup
- tsconfig.json

## God Nodes (most connected - your core abstractions)
1. `get_weather_data()` - 28 edges
2. `compilerOptions` - 18 edges
3. `App()` - 17 edges
4. `get_weather_forecast_text()` - 16 edges
5. `TestSessionsBoundaryAdversarial` - 15 edges
6. `TestSessionsAPI` - 15 edges
7. `compilerOptions` - 15 edges
8. `geocode_location()` - 14 edges
9. `normalize_weather_code()` - 14 edges
10. `TestTripsAPIDelete` - 13 edges

## Surprising Connections (you probably didn't know these)
- `resolve_destination_coordinates()` --calls--> `geocode_location()`  [EXTRACTED]
  backend/routers/geocode.py → providers/weather.py
- `main()` --indirect_call--> `page_dashboard()`  [INFERRED]
  app.py → pages/dashboard.py
- `main()` --indirect_call--> `page_tasks()`  [INFERRED]
  app.py → pages/save_tasks.py
- `chat_endpoint()` --calls--> `agentic_task()`  [EXTRACTED]
  backend/routers/chat.py → ai_agent.py
- `get_directions()` --calls--> `compute_route()`  [EXTRACTED]
  ai_agent.py → providers/maps.py

## Import Cycles
- None detected.

## Communities (37 total, 25 thin omitted)

### Community 0 - "geocode.py"
Cohesion: 0.05
Nodes (31): _build_place_queries(), geocode_batch(), geocode_single(), _haversine_km(), _is_within_destination(), resolve_destination_coordinates(), resolve_place_coordinates(), _resolve_with_nominatim() (+23 more)

### Community 1 - "ai_agent.py"
Cohesion: 0.06
Nodes (13): agentic_task(), generate_itinerary(), get_directions(), outer_trip(), main(), DBHelper, save_contacts(), page_dashboard() (+5 more)

### Community 2 - "App.tsx"
Cohesion: 0.09
Nodes (48): batchGeocode(), deleteSession(), deleteTrip(), fetchSessions(), fetchTripDetail(), fetchTrips(), saveSession(), sendChat() (+40 more)

### Community 3 - "test_maps_tools.py"
Cohesion: 0.06
Nodes (19): find_hotels(), find_nearby(), find_places(), find_restaurants(), _format_places_text(), get_current_location(), get_place_details(), reset_active_user_location() (+11 more)

### Community 4 - "package.json"
Cohesion: 0.07
Nodes (33): dependencies, leaflet, lucide-react, react, react-dom, react-markdown, @types/leaflet, name (+25 more)

### Community 6 - "normalize_weather_code"
Cohesion: 0.11
Nodes (3): normalize_weather_code(), TestWMOCodeNormalization, TestWeatherConditionNormalization

### Community 9 - "compilerOptions"
Cohesion: 0.10
Nodes (19): compilerOptions, allowArbitraryExtensions, allowImportingTsExtensions, erasableSyntaxOnly, jsx, lib, module, moduleDetection (+11 more)

### Community 10 - "get_weather_forecast_text"
Cohesion: 0.12
Nodes (3): get_weather_forecast_text(), TestBoundaryDays, TestWeatherForecastFormatting

### Community 11 - "test_weather_unit.py"
Cohesion: 0.22
Nodes (3): fetch_forecast(), _fetch_openweather(), geocode_location()

### Community 12 - "compilerOptions"
Cohesion: 0.12
Nodes (16): compilerOptions, allowImportingTsExtensions, erasableSyntaxOnly, lib, module, moduleDetection, noEmit, noFallthroughCasesInSwitch (+8 more)

### Community 16 - "devDependencies"
Cohesion: 0.13
Nodes (15): devDependencies, eslint, @eslint/js, eslint-plugin-react-hooks, eslint-plugin-react-refresh, globals, tailwindcss, @tailwindcss/vite (+7 more)

### Community 17 - "get_weather_data"
Cohesion: 0.16
Nodes (3): get_weather_data(), TestUnusualExtremeDestinations, TestOpenWeatherProviderIntegration

## Knowledge Gaps
- **6 isolated node(s):** `tailwindcss`, `@types/leaflet`, `@types/node`, `@types/react`, `@types/react-dom` (+1 more)
  These have ≤1 connection - possible missing edges. (Counts symbols only; 286 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **25 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TestSessionsAPI` connect `TestSessionsAPI` to `ai_agent.py`?**
  _High betweenness centrality (0.064) - this node is a cross-community bridge._
- **What connects `tailwindcss`, `@types/leaflet`, `@types/node` to the rest of the system?**
  _6 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `geocode.py` be split into smaller, more focused modules?**
  _Cohesion score 0.05134575569358178 - nodes in this community are weakly interconnected._
- **Why does `get_weather_data()` connect `get_weather_data` to `normalize_weather_code`, `get_weather_forecast_text`, `test_weather_unit.py`, `TestWeatherErrorHandling`, `TestMalformedQueries`, `TestLiveWeatherRetrieval`?**
  _High betweenness centrality (0.061) - this node is a cross-community bridge._
- **Should `ai_agent.py` be split into smaller, more focused modules?**
  _Cohesion score 0.055178652193577565 - nodes in this community are weakly interconnected._
- **Why does `TestTripsAPIDelete` connect `TestTripsAPIDelete` to `ai_agent.py`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._
- **Should `App.tsx` be split into smaller, more focused modules?**
  _Cohesion score 0.08832425892316999 - nodes in this community are weakly interconnected._