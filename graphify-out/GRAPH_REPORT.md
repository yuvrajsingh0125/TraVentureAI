# Graph Report - TraVentureAI  (2026-10-29)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 90 nodes · 150 edges · 12 communities (4 shown, 8 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 14 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `6740fb55`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- ai_agent.py
- trips.py
- agentic_task
- databases.py
- chat.py

## God Nodes (most connected - your core abstractions)
1. `DBHelper` - 10 edges
2. `agentic_task()` - 9 edges
3. `search_places()` - 8 edges
4. `compute_route()` - 6 edges
5. `search_nearby()` - 6 edges
6. `_format_places_text()` - 6 edges
7. `chat_endpoint()` - 6 edges
8. `page_tasks()` - 5 edges
9. `save_contacts()` - 5 edges
10. `ChatRequest` - 4 edges

## Surprising Connections (you probably didn't know these)
- `get_directions()` --calls--> `compute_route()`  [EXTRACTED]
  ai_agent.py → providers/maps.py
- `chat_endpoint()` --calls--> `agentic_task()`  [EXTRACTED]
  backend/routers/chat.py → ai_agent.py
- `main()` --indirect_call--> `page_dashboard()`  [INFERRED]
  app.py → pages/dashboard.py
- `main()` --indirect_call--> `page_tasks()`  [INFERRED]
  app.py → pages/save_tasks.py
- `find_nearby()` --calls--> `search_nearby()`  [EXTRACTED]
  ai_agent.py → providers/maps.py

## Import Cycles
- None detected.

## Communities (12 total, 8 thin omitted)

### Community 0 - "ai_agent.py"
Cohesion: 0.18
Nodes (10): find_hotels(), find_nearby(), find_places(), find_restaurants(), _format_places_text(), get_directions(), compute_route(), _normalize_place() (+2 more)

### Community 1 - "trips.py"
Cohesion: 0.16
Nodes (4): health_check(), get_trip_detail(), list_trips(), _serialize_trip()

### Community 2 - "agentic_task"
Cohesion: 0.30
Nodes (6): agentic_task(), generate_itinerary(), outer_trip(), main(), page_dashboard(), page_tasks()

### Community 4 - "chat.py"
Cohesion: 0.29
Nodes (4): chat_endpoint(), ChatMessage, ChatRequest, ChatResponse

## Knowledge Gaps
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `DBHelper` connect `databases.py` to `agentic_task`?**
  _High betweenness centrality (0.119) - this node is a cross-community bridge._
- **Why does `agentic_task()` connect `agentic_task` to `ai_agent.py`, `chat.py`?**
  _High betweenness centrality (0.054) - this node is a cross-community bridge._