# Graph Report - TraVentureAI  (2026-12-03)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 677 nodes · 1162 edges · 48 communities (21 shown, 27 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 34 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `8ee6d3bd`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- App.tsx
- geocode.py
- TestSessionsAPI
- time
- ai_agent.py
- normalize_weather_code
- TestTripsAPIDelete
- TestAIAgentToolRegistryIntegration
- test_planner_and_geocode.py
- get_weather_forecast_text
- chat.py
- main.py
- databases.py
- package.json
- compilerOptions
- TestSessionsBoundaryAdversarial
- trips.py
- schemas.py
- get_weather_data
- compilerOptions
- TestGeocodeAPI
- test_weather_unit.py
- test_maps_tools.py
- get_weather
- devDependencies
- TestSessionNotFoundAndLifecycle
- TestMalformedQueries
- .test_generate_itinerary_enforces_five_days_budget_dining_stays
- cleanup_test_sessions
- TestLiveWeatherRetrieval
- test_sessions_stress.py
- dependencies
- TestBoundaryDays
- TestWeatherForecastFormatting
- scripts
- vite.config.ts
- tsconfig.json
- _short_area_label

## God Nodes (most connected - your core abstractions)
1. `get_weather_data()` - 28 edges
2. `compilerOptions` - 18 edges
3. `App()` - 17 edges
4. `get_weather_forecast_text()` - 16 edges
5. `TestSessionsBoundaryAdversarial` - 15 edges
6. `TestSessionsAPI` - 15 edges
7. `search_places()` - 15 edges
8. `compilerOptions` - 15 edges
9. `normalize_weather_code()` - 14 edges
10. `generate_itinerary()` - 14 edges

## Surprising Connections (you probably didn't know these)
- `resolve_destination_coordinates()` --calls--> `geocode_location()`  [EXTRACTED]
  backend/routers/geocode.py → providers/weather.py
- `_resolve_with_google_places()` --calls--> `search_places()`  [EXTRACTED]
  backend/routers/geocode.py → providers/maps.py
- `chat_endpoint()` --calls--> `agentic_task()`  [EXTRACTED]
  backend/routers/chat.py → ai_agent.py
- `get_place_details()` --calls--> `fetch_place_details()`  [EXTRACTED]
  ai_agent.py → providers/maps.py
- `get_weather()` --calls--> `get_weather_forecast_text()`  [EXTRACTED]
  ai_agent.py → providers/weather.py

## Import Cycles
- None detected.

## Communities (48 total, 27 thin omitted)

### Community 0 - "App.tsx"
Cohesion: 0.07
Nodes (59): batchGeocode(), deleteSession(), deleteTrip(), fetchSessions(), fetchTripDetail(), fetchTrips(), saveSession(), sendChat() (+51 more)

### Community 1 - "geocode.py"
Cohesion: 0.09
Nodes (15): _build_place_queries(), _cache_get(), _cache_miss(), _cache_set(), geocode_batch(), geocode_single(), _get_http_session(), _haversine_km() (+7 more)

### Community 3 - "time"
Cohesion: 0.13
Nodes (8): agentic_task(), main(), DBHelper, save_contacts(), page_dashboard(), page_tasks(), main(), post_chat()

### Community 4 - "ai_agent.py"
Cohesion: 0.16
Nodes (12): find_hotels(), find_nearby(), find_places(), find_restaurants(), _format_places_text(), get_directions(), _resolve_anchor_point(), compute_route() (+4 more)

### Community 5 - "normalize_weather_code"
Cohesion: 0.11
Nodes (3): normalize_weather_code(), TestWMOCodeNormalization, TestWeatherConditionNormalization

### Community 8 - "test_planner_and_geocode.py"
Cohesion: 0.15
Nodes (10): _build_route_overview(), _build_stay_hubs(), _cluster_places_into_days(), _discover_zone_dining(), generate_itinerary(), _haversine_km(), _order_places_round_trip(), outer_trip() (+2 more)

### Community 9 - "get_weather_forecast_text"
Cohesion: 0.11
Nodes (3): geocode_location(), get_weather_forecast_text(), TestWeatherErrorHandling

### Community 10 - "chat.py"
Cohesion: 0.14
Nodes (8): get_active_turn_trip_id(), get_current_location(), reset_active_turn_trip_id(), reset_active_user_location(), set_active_turn_trip_id(), set_active_user_location(), chat_endpoint(), TestCurrentLocationTool

### Community 11 - "main.py"
Cohesion: 0.12
Nodes (7): health_check(), delete_session(), get_session(), list_sessions(), save_session(), SessionDeleteResponse, SessionModel

### Community 13 - "package.json"
Cohesion: 0.13
Nodes (18): name, private, type, version, eslint, @eslint/js, eslint-plugin-react-hooks, eslint-plugin-react-refresh (+10 more)

### Community 14 - "compilerOptions"
Cohesion: 0.10
Nodes (19): compilerOptions, allowArbitraryExtensions, allowImportingTsExtensions, erasableSyntaxOnly, jsx, lib, module, moduleDetection (+11 more)

### Community 16 - "trips.py"
Cohesion: 0.15
Nodes (8): delete_trip(), get_trip_detail(), list_trips(), _serialize_trip(), update_trip_plan(), _validate_trip_oid(), TripDeleteResponse, TripPlanUpdateRequest

### Community 17 - "schemas.py"
Cohesion: 0.19
Nodes (16): ActivityItem, BudgetBreakdown, BudgetCategoryItem, ChatMessage, ChatRequest, ChatResponse, DayPlanItem, DiningOptionItem (+8 more)

### Community 18 - "get_weather_data"
Cohesion: 0.14
Nodes (4): fetch_forecast(), get_weather_data(), TestUnusualExtremeDestinations, TestOpenWeatherProviderIntegration

### Community 19 - "compilerOptions"
Cohesion: 0.12
Nodes (16): compilerOptions, allowImportingTsExtensions, erasableSyntaxOnly, lib, module, moduleDetection, noEmit, noFallthroughCasesInSwitch (+8 more)

### Community 22 - "test_maps_tools.py"
Cohesion: 0.16
Nodes (3): get_place_details(), TestMapsToolsRegistry, TestPlaceDetailsTool

### Community 24 - "devDependencies"
Cohesion: 0.13
Nodes (15): devDependencies, eslint, @eslint/js, eslint-plugin-react-hooks, eslint-plugin-react-refresh, globals, tailwindcss, @tailwindcss/vite (+7 more)

### Community 27 - ".test_generate_itinerary_enforces_five_days_budget_dining_stays"
Cohesion: 0.25
Nodes (3): get_itinerary(), _mock_place(), TestChatTripSyncAndGeocodePersistence

### Community 31 - "dependencies"
Cohesion: 0.29
Nodes (7): dependencies, leaflet, lucide-react, react, react-dom, react-markdown, @types/leaflet

### Community 34 - "scripts"
Cohesion: 0.40
Nodes (5): scripts, build, dev, lint, preview

### Community 35 - "vite.config.ts"
Cohesion: 0.50
Nodes (3): @tailwindcss/vite, vite, @vitejs/plugin-react

## Knowledge Gaps
- **6 isolated node(s):** `tailwindcss`, `@types/leaflet`, `@types/node`, `@types/react`, `@types/react-dom` (+1 more)
  These have ≤1 connection - possible missing edges. (Counts symbols only; 313 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **27 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TestSessionsAPI` connect `TestSessionsAPI` to `databases.py`?**
  _High betweenness centrality (0.059) - this node is a cross-community bridge._
- **What connects `tailwindcss`, `@types/leaflet`, `@types/node` to the rest of the system?**
  _6 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `App.tsx` be split into smaller, more focused modules?**
  _Cohesion score 0.06905370843989769 - nodes in this community are weakly interconnected._
- **Why does `get_weather_data()` connect `get_weather_data` to `TestBoundaryDays`, `normalize_weather_code`, `get_weather_forecast_text`, `test_weather_unit.py`, `TestMalformedQueries`, `TestLiveWeatherRetrieval`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._
- **Should `geocode.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0945945945945946 - nodes in this community are weakly interconnected._
- **Why does `TestTripsAPIDelete` connect `TestTripsAPIDelete` to `databases.py`?**
  _High betweenness centrality (0.050) - this node is a cross-community bridge._
- **Should `TestSessionsAPI` be split into smaller, more focused modules?**
  _Cohesion score 0.07142857142857142 - nodes in this community are weakly interconnected._