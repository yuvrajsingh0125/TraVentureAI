# Graph Report - TraVentureAI  (2026-11-01)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 96 nodes · 164 edges · 13 communities (5 shown, 8 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 14 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `5bd60bb1`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- config.py
- trips.py
- databases.py
- ai_agent.py
- requests
- chat.py
- app.py

## God Nodes (most connected - your core abstractions)
1. `DBHelper` - 10 edges
2. `agentic_task()` - 10 edges
3. `search_places()` - 8 edges
4. `search_nearby()` - 6 edges
5. `_format_places_text()` - 6 edges
6. `compute_route()` - 6 edges
7. `main()` - 6 edges
8. `chat_endpoint()` - 6 edges
9. `save_contacts()` - 5 edges
10. `page_tasks()` - 5 edges

## Surprising Connections (you probably didn't know these)
- `main()` --indirect_call--> `page_tasks()`  [INFERRED]
  app.py → pages/save_tasks.py
- `chat_endpoint()` --calls--> `agentic_task()`  [EXTRACTED]
  backend/routers/chat.py → ai_agent.py
- `get_directions()` --calls--> `compute_route()`  [EXTRACTED]
  ai_agent.py → providers/maps.py
- `main()` --indirect_call--> `page_dashboard()`  [INFERRED]
  app.py → pages/dashboard.py
- `find_nearby()` --calls--> `search_nearby()`  [EXTRACTED]
  ai_agent.py → providers/maps.py

## Import Cycles
- None detected.

## Communities (13 total, 8 thin omitted)

### Community 0 - "config.py"
Cohesion: 0.14
Nodes (8): find_hotels(), find_nearby(), find_places(), find_restaurants(), _format_places_text(), _normalize_place(), search_nearby(), search_places()

### Community 1 - "trips.py"
Cohesion: 0.16
Nodes (4): health_check(), get_trip_detail(), list_trips(), _serialize_trip()

### Community 3 - "ai_agent.py"
Cohesion: 0.36
Nodes (4): agentic_task(), generate_itinerary(), outer_trip(), page_tasks()

### Community 4 - "requests"
Cohesion: 0.25
Nodes (4): get_directions(), compute_route(), main(), post_chat()

### Community 5 - "chat.py"
Cohesion: 0.29
Nodes (4): chat_endpoint(), ChatMessage, ChatRequest, ChatResponse

## Knowledge Gaps
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `DBHelper` connect `databases.py` to `app.py`?**
  _High betweenness centrality (0.112) - this node is a cross-community bridge._
- **Should `config.py` be split into smaller, more focused modules?**
  _Cohesion score 0.14035087719298245 - nodes in this community are weakly interconnected._
- **Why does `agentic_task()` connect `ai_agent.py` to `chat.py`?**
  _High betweenness centrality (0.066) - this node is a cross-community bridge._
- **Why does `chat_endpoint()` connect `chat.py` to `ai_agent.py`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._