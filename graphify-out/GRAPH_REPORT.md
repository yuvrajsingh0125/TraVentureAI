# Graph Report - TraVentureAI  (2026-11-06)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 547 nodes · 869 edges · 37 communities (10 shown, 27 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 27 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `35b34bdc`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- geocode.py
- App.tsx
- ai_agent.py
- databases.py
- package.json
- TestSessionsAPI
- normalize_weather_code
- TestAIAgentToolRegistryIntegration
- compilerOptions
- TestTripsAPIDelete
- get_weather_data
- compilerOptions
- TestWeatherErrorHandling
- TestSessionsBoundaryAdversarial
- get_weather
- devDependencies
- TestGeocodeAPI
- TestMalformedQueries
- test_weather_unit.py
- TestSessionNotFoundAndLifecycle
- cleanup_test_sessions
- TestLiveWeatherRetrieval
- TestBoundaryDays
- TestAtlasFixtureCleanup
- tsconfig.json

## God Nodes (most connected - your core abstractions)
1. `get_weather_data()` - 26 edges
2. `compilerOptions` - 18 edges
3. `App()` - 16 edges
4. `get_weather_forecast_text()` - 16 edges
5. `TestSessionsBoundaryAdversarial` - 15 edges
6. `TestSessionsAPI` - 15 edges
7. `compilerOptions` - 15 edges
8. `geocode_location()` - 14 edges
9. `normalize_weather_code()` - 14 edges
10. `TestAIAgentToolRegistryIntegration` - 13 edges

## Surprising Connections (you probably didn't know these)
- `get_weather()` --calls--> `get_weather_forecast_text()`  [EXTRACTED]
  ai_agent.py → providers/weather.py
- `main()` --indirect_call--> `page_dashboard()`  [INFERRED]
  app.py → pages/dashboard.py
- `main()` --indirect_call--> `page_tasks()`  [INFERRED]
  app.py → pages/save_tasks.py
- `get_directions()` --calls--> `compute_route()`  [EXTRACTED]
  ai_agent.py → providers/maps.py
- `resolve_destination_coordinates()` --calls--> `geocode_location()`  [EXTRACTED]
  backend/routers/geocode.py → providers/weather.py

## Import Cycles
- None detected.

## Communities (37 total, 27 thin omitted)

### Community 0 - "geocode.py"
Cohesion: 0.06
Nodes (22): health_check(), geocode_batch(), geocode_single(), resolve_destination_coordinates(), resolve_place_coordinates(), _resolve_with_nominatim(), delete_session(), get_session() (+14 more)

### Community 1 - "App.tsx"
Cohesion: 0.08
Nodes (47): batchGeocode(), deleteSession(), deleteTrip(), fetchSessions(), fetchTripDetail(), fetchTrips(), saveSession(), sendChat() (+39 more)

### Community 2 - "ai_agent.py"
Cohesion: 0.09
Nodes (21): agentic_task(), find_hotels(), find_nearby(), find_places(), find_restaurants(), _format_places_text(), generate_itinerary(), get_directions() (+13 more)

### Community 3 - "databases.py"
Cohesion: 0.08
Nodes (3): DBHelper, save_contacts(), run_challenge_suite()

### Community 4 - "package.json"
Cohesion: 0.07
Nodes (31): dependencies, leaflet, lucide-react, react, react-dom, react-markdown, @types/leaflet, name (+23 more)

### Community 6 - "normalize_weather_code"
Cohesion: 0.11
Nodes (3): normalize_weather_code(), TestWMOCodeNormalization, TestWeatherConditionNormalization

### Community 8 - "compilerOptions"
Cohesion: 0.10
Nodes (19): compilerOptions, allowArbitraryExtensions, allowImportingTsExtensions, erasableSyntaxOnly, jsx, lib, module, moduleDetection (+11 more)

### Community 10 - "get_weather_data"
Cohesion: 0.16
Nodes (3): fetch_forecast(), get_weather_data(), TestUnusualExtremeDestinations

### Community 11 - "compilerOptions"
Cohesion: 0.12
Nodes (16): compilerOptions, allowImportingTsExtensions, erasableSyntaxOnly, lib, module, moduleDetection, noEmit, noFallthroughCasesInSwitch (+8 more)

### Community 15 - "devDependencies"
Cohesion: 0.13
Nodes (15): devDependencies, eslint, @eslint/js, eslint-plugin-react-hooks, eslint-plugin-react-refresh, globals, tailwindcss, @tailwindcss/vite (+7 more)

## Knowledge Gaps
- **6 isolated node(s):** `tailwindcss`, `@types/leaflet`, `@types/node`, `@types/react`, `@types/react-dom` (+1 more)
  These have ≤1 connection - possible missing edges. (Counts symbols only; 261 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **27 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TestSessionsAPI` connect `TestSessionsAPI` to `databases.py`?**
  _High betweenness centrality (0.069) - this node is a cross-community bridge._
- **What connects `tailwindcss`, `@types/leaflet`, `@types/node` to the rest of the system?**
  _6 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `geocode.py` be split into smaller, more focused modules?**
  _Cohesion score 0.05901639344262295 - nodes in this community are weakly interconnected._
- **Why does `get_weather_data()` connect `get_weather_data` to `geocode.py`, `normalize_weather_code`, `TestWeatherErrorHandling`, `TestMalformedQueries`, `test_weather_unit.py`, `TestLiveWeatherRetrieval`, `TestBoundaryDays`?**
  _High betweenness centrality (0.061) - this node is a cross-community bridge._
- **Should `App.tsx` be split into smaller, more focused modules?**
  _Cohesion score 0.08270676691729323 - nodes in this community are weakly interconnected._
- **Why does `TestAIAgentToolRegistryIntegration` connect `TestAIAgentToolRegistryIntegration` to `test_weather_unit.py`?**
  _High betweenness centrality (0.059) - this node is a cross-community bridge._
- **Should `ai_agent.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08787878787878788 - nodes in this community are weakly interconnected._