# Graph Report - TraVentureAI  (2026-10-26)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 61 nodes · 105 edges · 9 communities (3 shown, 6 thin omitted)
- Extraction: 89% EXTRACTED · 11% INFERRED · 0% AMBIGUOUS · INFERRED: 12 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `770a0bbe`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- ai_agent.py
- app.py
- DBHelper
- maps.py

## God Nodes (most connected - your core abstractions)
1. `DBHelper` - 10 edges
2. `search_places()` - 8 edges
3. `agentic_task()` - 7 edges
4. `_format_places_text()` - 6 edges
5. `compute_route()` - 6 edges
6. `search_nearby()` - 6 edges
7. `page_tasks()` - 5 edges
8. `save_contacts()` - 5 edges
9. `main()` - 4 edges
10. `page_dashboard()` - 4 edges

## Surprising Connections (you probably didn't know these)
- `main()` --indirect_call--> `page_dashboard()`  [INFERRED]
  app.py → pages/dashboard.py
- `main()` --indirect_call--> `page_tasks()`  [INFERRED]
  app.py → pages/save_tasks.py
- `get_directions()` --calls--> `compute_route()`  [EXTRACTED]
  ai_agent.py → providers/maps.py
- `find_hotels()` --calls--> `search_places()`  [EXTRACTED]
  ai_agent.py → providers/maps.py
- `find_places()` --calls--> `search_places()`  [EXTRACTED]
  ai_agent.py → providers/maps.py

## Import Cycles
- None detected.

## Communities (9 total, 6 thin omitted)

### Community 0 - "ai_agent.py"
Cohesion: 0.27
Nodes (7): find_hotels(), find_places(), find_restaurants(), _format_places_text(), generate_itinerary(), outer_trip(), search_places()

### Community 1 - "app.py"
Cohesion: 0.36
Nodes (4): agentic_task(), main(), page_dashboard(), page_tasks()

### Community 3 - "maps.py"
Cohesion: 0.24
Nodes (5): find_nearby(), get_directions(), compute_route(), _normalize_place(), search_nearby()

## Knowledge Gaps
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `DBHelper` connect `DBHelper` to `app.py`?**
  _High betweenness centrality (0.176) - this node is a cross-community bridge._
- **Why does `compute_route()` connect `maps.py` to `ai_agent.py`?**
  _High betweenness centrality (0.067) - this node is a cross-community bridge._
- **Why does `search_places()` connect `ai_agent.py` to `maps.py`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._