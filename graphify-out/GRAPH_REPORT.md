# Graph Report - TraVentureAI  (2026-11-06)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 498 nodes · 770 edges · 38 communities (9 shown, 29 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 24 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `5417760f`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- databases.py
- App.tsx
- ai_agent.py
- package.json
- TestSessionsAPI
- TestAIAgentToolRegistryIntegration
- agentic_task
- compilerOptions
- TestTripsAPIDelete
- get_weather_forecast_text
- get_weather_data
- compilerOptions
- TestSessionsBoundaryAdversarial
- get_weather
- devDependencies
- normalize_weather_code
- TestSessionNotFoundAndLifecycle
- TestMalformedQueries
- TestUnusualExtremeDestinations
- TestWeatherConditionNormalization
- cleanup_test_sessions
- TestLiveWeatherRetrieval
- TestBoundaryDays
- TestWeatherForecastFormatting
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
8. `normalize_weather_code()` - 14 edges
9. `TestAIAgentToolRegistryIntegration` - 13 edges
10. `geocode_location()` - 12 edges

## Surprising Connections (you probably didn't know these)
- `chat_endpoint()` --calls--> `agentic_task()`  [EXTRACTED]
  backend/routers/chat.py → ai_agent.py
- `get_weather()` --calls--> `get_weather_forecast_text()`  [EXTRACTED]
  ai_agent.py → providers/weather.py
- `get_directions()` --calls--> `compute_route()`  [EXTRACTED]
  ai_agent.py → providers/maps.py
- `main()` --indirect_call--> `page_tasks()`  [INFERRED]
  app.py → pages/save_tasks.py
- `main()` --indirect_call--> `page_dashboard()`  [INFERRED]
  app.py → pages/dashboard.py

## Import Cycles
- None detected.

## Communities (38 total, 29 thin omitted)

### Community 0 - "databases.py"
Cohesion: 0.05
Nodes (17): health_check(), chat_endpoint(), delete_session(), get_session(), list_sessions(), save_session(), delete_trip(), get_trip_detail() (+9 more)

### Community 1 - "App.tsx"
Cohesion: 0.11
Nodes (36): deleteSession(), deleteTrip(), fetchSessions(), fetchTripDetail(), fetchTrips(), saveSession(), sendChat(), App() (+28 more)

### Community 2 - "ai_agent.py"
Cohesion: 0.10
Nodes (14): find_hotels(), find_nearby(), find_places(), find_restaurants(), _format_places_text(), generate_itinerary(), get_directions(), outer_trip() (+6 more)

### Community 3 - "package.json"
Cohesion: 0.08
Nodes (28): dependencies, lucide-react, react, react-dom, react-markdown, name, private, scripts (+20 more)

### Community 6 - "agentic_task"
Cohesion: 0.18
Nodes (6): agentic_task(), main(), DBHelper, save_contacts(), page_dashboard(), page_tasks()

### Community 7 - "compilerOptions"
Cohesion: 0.10
Nodes (19): compilerOptions, allowArbitraryExtensions, allowImportingTsExtensions, erasableSyntaxOnly, jsx, lib, module, moduleDetection (+11 more)

### Community 10 - "get_weather_data"
Cohesion: 0.21
Nodes (3): fetch_forecast(), geocode_location(), get_weather_data()

### Community 11 - "compilerOptions"
Cohesion: 0.12
Nodes (16): compilerOptions, allowImportingTsExtensions, erasableSyntaxOnly, lib, module, moduleDetection, noEmit, noFallthroughCasesInSwitch (+8 more)

### Community 14 - "devDependencies"
Cohesion: 0.13
Nodes (15): devDependencies, eslint, @eslint/js, eslint-plugin-react-hooks, eslint-plugin-react-refresh, globals, tailwindcss, @tailwindcss/vite (+7 more)

## Knowledge Gaps
- **5 isolated node(s):** `tailwindcss`, `@types/node`, `@types/react`, `@types/react-dom`, `typescript`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 241 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **29 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TestSessionsAPI` connect `TestSessionsAPI` to `databases.py`?**
  _High betweenness centrality (0.075) - this node is a cross-community bridge._
- **What connects `tailwindcss`, `@types/node`, `@types/react` to the rest of the system?**
  _5 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `databases.py` be split into smaller, more focused modules?**
  _Cohesion score 0.052464947987336044 - nodes in this community are weakly interconnected._
- **Why does `get_weather_data()` connect `get_weather_data` to `get_weather_forecast_text`, `normalize_weather_code`, `TestMalformedQueries`, `TestUnusualExtremeDestinations`, `TestLiveWeatherRetrieval`, `TestBoundaryDays`?**
  _High betweenness centrality (0.065) - this node is a cross-community bridge._
- **Should `App.tsx` be split into smaller, more focused modules?**
  _Cohesion score 0.10606060606060606 - nodes in this community are weakly interconnected._
- **Why does `TestAIAgentToolRegistryIntegration` connect `TestAIAgentToolRegistryIntegration` to `get_weather_data`?**
  _High betweenness centrality (0.065) - this node is a cross-community bridge._
- **Should `ai_agent.py` be split into smaller, more focused modules?**
  _Cohesion score 0.1 - nodes in this community are weakly interconnected._