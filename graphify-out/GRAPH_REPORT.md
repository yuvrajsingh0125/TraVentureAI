# Graph Report - TraVentureAI  (2026-10-26)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 62 nodes · 108 edges · 10 communities (3 shown, 7 thin omitted)
- Extraction: 89% EXTRACTED · 11% INFERRED · 0% AMBIGUOUS · INFERRED: 12 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `658c3dd7`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- ai_agent.py
- maps.py
- DBHelper
- search_places
- app.py

## God Nodes (most connected - your core abstractions)
1. `DBHelper` - 10 edges
2. `search_places()` - 8 edges
3. `agentic_task()` - 7 edges
4. `compute_route()` - 6 edges
5. `search_nearby()` - 6 edges
6. `_format_places_text()` - 6 edges
7. `page_tasks()` - 5 edges
8. `save_contacts()` - 5 edges
9. `generate_itinerary()` - 4 edges
10. `_normalize_place()` - 4 edges

## Surprising Connections (you probably didn't know these)
- `main()` --indirect_call--> `page_tasks()`  [INFERRED]
  app.py → pages/save_tasks.py
- `get_directions()` --calls--> `compute_route()`  [EXTRACTED]
  ai_agent.py → providers/maps.py
- `find_nearby()` --calls--> `search_nearby()`  [EXTRACTED]
  ai_agent.py → providers/maps.py
- `main()` --indirect_call--> `page_dashboard()`  [INFERRED]
  app.py → pages/dashboard.py
- `page_tasks()` --calls--> `agentic_task()`  [EXTRACTED]
  pages/save_tasks.py → ai_agent.py

## Import Cycles
- None detected.

## Communities (10 total, 7 thin omitted)

### Community 0 - "ai_agent.py"
Cohesion: 0.31
Nodes (4): agentic_task(), generate_itinerary(), outer_trip(), page_tasks()

### Community 2 - "maps.py"
Cohesion: 0.27
Nodes (4): get_directions(), compute_route(), _normalize_place(), search_nearby()

### Community 4 - "search_places"
Cohesion: 0.32
Nodes (6): find_hotels(), find_nearby(), find_places(), find_restaurants(), _format_places_text(), search_places()

## Knowledge Gaps
- **7 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `DBHelper` connect `DBHelper` to `config.py`, `app.py`?**
  _High betweenness centrality (0.173) - this node is a cross-community bridge._
- **Why does `compute_route()` connect `maps.py` to `ai_agent.py`?**
  _High betweenness centrality (0.066) - this node is a cross-community bridge._
- **Why does `search_places()` connect `search_places` to `ai_agent.py`, `maps.py`?**
  _High betweenness centrality (0.054) - this node is a cross-community bridge._