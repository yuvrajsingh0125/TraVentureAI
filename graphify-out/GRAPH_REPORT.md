# Graph Report - TraVentureAI  (2026-12-21)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 863 nodes · 1688 edges · 58 communities (20 shown, 38 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 56 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `707f94e3`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- App.tsx
- migrate_traventure_to_itineraries.py
- geocode.py
- package.json
- test_maps_tools.py
- TestSessionsAPI
- get_weather_data
- get_weather_forecast_text
- AuthContext
- normalize_weather_code
- TestTripsAPIDelete
- TestAIAgentToolRegistryIntegration
- chat.py
- test_planner_and_geocode.py
- providers.py
- compilerOptions
- TestAuthAndRBAC
- TestGeocodeAPI
- compilerOptions
- ai_agent.py
- TestSessionsBoundaryAdversarial
- _cluster_places_into_days
- get_weather
- TestChatSyncEndpoint
- sessions.py
- main.py
- update_trip_plan
- set_active_user_location
- TestAgentCanonicalMutations
- TestSessionNotFoundAndLifecycle
- TestUnusualExtremeDestinations
- smoke_test_api.py
- cleanup_test_sessions
- TestLiveWeatherRetrieval
- run_challenge_suite
- TestBoundaryDays
- TestAtlasFixtureCleanup
- tsconfig.json
- TestMapsToolsRegistry
- TestOpenWeatherProviderIntegration

## God Nodes (most connected - your core abstractions)
1. `AuthContext` - 44 edges
2. `get_weather_data()` - 30 edges
3. `search_places()` - 19 edges
4. `compilerOptions` - 18 edges
5. `App()` - 16 edges
6. `to_canonical_budget_breakdown()` - 16 edges
7. `chat_endpoint()` - 16 edges
8. `_run_generate_itinerary()` - 16 edges
9. `canonical_update_one()` - 16 edges
10. `get_weather_forecast_text()` - 16 edges

## Surprising Connections (you probably didn't know these)
- `TestChatTripSyncAndGeocodePersistence` --uses--> `AuthContext`  [INFERRED]
  tests/test_planner_and_geocode.py → backend/auth.py
- `TestPlannerClusteringAndStays` --uses--> `AuthContext`  [INFERRED]
  tests/test_planner_and_geocode.py → backend/auth.py
- `TestAuthAndRBAC` --uses--> `AuthContext`  [INFERRED]
  tests/test_auth_rbac.py → backend/auth.py
- `TestAgentCanonicalMutations` --uses--> `AuthContext`  [INFERRED]
  tests/test_canonical_mapper.py → backend/auth.py
- `get_active_auth_context()` --uses--> `AuthContext`  [INFERRED]
  ai_agent.py → backend/auth.py

## Import Cycles
- None detected.

## Communities (58 total, 38 thin omitted)

### Community 0 - "App.tsx"
Cohesion: 0.05
Nodes (74): batchGeocode(), deleteSession(), deleteTrip(), fetchSessions(), fetchTripDetail(), fetchTrips(), saveSession(), sendChat() (+66 more)

### Community 1 - "migrate_traventure_to_itineraries.py"
Cohesion: 0.06
Nodes (23): _classify_budget_bucket(), _format_duration_str(), _map_activity_to_canonical(), parse_iso_date(), _parse_numeric_amount(), sanitize_bson(), serialize_canonical_trip(), to_canonical_budget_breakdown() (+15 more)

### Community 2 - "geocode.py"
Cohesion: 0.06
Nodes (35): _build_place_queries(), _cache_get(), _cache_miss(), _cache_set(), geocode_batch(), geocode_single(), _get_http_session(), _haversine_km() (+27 more)

### Community 3 - "package.json"
Cohesion: 0.05
Nodes (46): dependencies, leaflet, lucide-react, react, react-dom, react-markdown, @types/leaflet, devDependencies (+38 more)

### Community 4 - "test_maps_tools.py"
Cohesion: 0.10
Nodes (10): get_directions(), get_place_details(), compute_route(), decode_polyline(), fetch_place_details(), _normalize_place(), normalize_travel_mode(), search_nearby() (+2 more)

### Community 6 - "get_weather_data"
Cohesion: 0.12
Nodes (5): fetch_forecast(), _fetch_openweather(), geocode_location(), get_weather_data(), TestMalformedQueries

### Community 8 - "get_weather_forecast_text"
Cohesion: 0.10
Nodes (3): get_weather_forecast_text(), TestWeatherErrorHandling, TestWeatherForecastFormatting

### Community 9 - "AuthContext"
Cohesion: 0.20
Nodes (9): get_itinerary(), AuthContext, can_delete_trip(), can_read_trip(), can_write_trip(), get_current_user(), scoped_trip_filter(), get_trip_detail() (+1 more)

### Community 10 - "normalize_weather_code"
Cohesion: 0.11
Nodes (3): normalize_weather_code(), TestWMOCodeNormalization, TestWeatherConditionNormalization

### Community 13 - "chat.py"
Cohesion: 0.13
Nodes (8): get_active_turn_trip_id(), reset_active_auth_context(), reset_active_turn_trip_id(), reset_active_user_location(), set_active_auth_context(), set_active_turn_trip_id(), chat_endpoint(), TestChatTripSyncAndGeocodePersistence

### Community 14 - "test_planner_and_geocode.py"
Cohesion: 0.14
Nodes (11): _canonicalize_activity_patch(), generate_itinerary(), get_active_auth_context(), outer_trip(), _parse_duration_days(), _resequence_stops(), _run_generate_itinerary(), _stop_matches() (+3 more)

### Community 15 - "providers.py"
Cohesion: 0.14
Nodes (8): DirectionsRequest, _normalize_waypoint(), provider_directions(), provider_hotels(), provider_places(), provider_restaurants(), provider_weather(), _raise_if_provider_error()

### Community 16 - "compilerOptions"
Cohesion: 0.10
Nodes (19): compilerOptions, allowArbitraryExtensions, allowImportingTsExtensions, erasableSyntaxOnly, jsx, lib, module, moduleDetection (+11 more)

### Community 19 - "compilerOptions"
Cohesion: 0.12
Nodes (16): compilerOptions, allowImportingTsExtensions, erasableSyntaxOnly, lib, module, moduleDetection, noEmit, noFallthroughCasesInSwitch (+8 more)

### Community 20 - "ai_agent.py"
Cohesion: 0.21
Nodes (9): agentic_task(), _discover_zone_dining(), find_hotels(), find_nearby(), find_places(), find_restaurants(), _format_places_text(), _resolve_anchor_point() (+1 more)

### Community 22 - "_cluster_places_into_days"
Cohesion: 0.16
Nodes (7): _build_route_overview(), _build_stay_hubs(), _cluster_places_into_days(), _haversine_km(), _order_places_round_trip(), _short_area_label(), _mock_place()

### Community 25 - "sessions.py"
Cohesion: 0.21
Nodes (5): delete_session(), get_session(), list_sessions(), save_session(), SessionModel

### Community 27 - "update_trip_plan"
Cohesion: 0.18
Nodes (4): delete_trip(), _serialize_trip(), update_trip_plan(), _validate_trip_oid()

### Community 28 - "set_active_user_location"
Cohesion: 0.24
Nodes (3): get_current_location(), set_active_user_location(), TestCurrentLocationTool

### Community 32 - "smoke_test_api.py"
Cohesion: 0.39
Nodes (3): build_auth_headers(), main(), post_chat()

## Knowledge Gaps
- **6 isolated node(s):** `tailwindcss`, `@types/leaflet`, `@types/node`, `@types/react`, `@types/react-dom` (+1 more)
  These have ≤1 connection - possible missing edges. (Counts symbols only; 380 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **38 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `AuthContext` connect `AuthContext` to `migrate_traventure_to_itineraries.py`, `geocode.py`, `chat.py`, `test_planner_and_geocode.py`, `providers.py`, `TestAuthAndRBAC`, `ai_agent.py`, `sessions.py`, `update_trip_plan`, `TestAgentCanonicalMutations`?**
  _High betweenness centrality (0.066) - this node is a cross-community bridge._
- **Are the 23 inferred relationships involving `AuthContext` (e.g. with `get_active_auth_context()` and `set_active_auth_context()`) actually correct?**
  _`AuthContext` has 23 INFERRED edges - model-reasoned connections that need verification._
- **What connects `tailwindcss`, `@types/leaflet`, `@types/node` to the rest of the system?**
  _6 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `App.tsx` be split into smaller, more focused modules?**
  _Cohesion score 0.053728949478749 - nodes in this community are weakly interconnected._
- **Why does `get_weather_data()` connect `get_weather_data` to `TestLiveWeatherRetrieval`, `TestBoundaryDays`, `os`, `get_weather_forecast_text`, `normalize_weather_code`, `TestOpenWeatherProviderIntegration`, `providers.py`, `TestUnusualExtremeDestinations`?**
  _High betweenness centrality (0.051) - this node is a cross-community bridge._
- **Should `migrate_traventure_to_itineraries.py` be split into smaller, more focused modules?**
  _Cohesion score 0.06252587991718427 - nodes in this community are weakly interconnected._
- **Why does `TestSessionsAPI` connect `TestSessionsAPI` to `os`?**
  _High betweenness centrality (0.048) - this node is a cross-community bridge._