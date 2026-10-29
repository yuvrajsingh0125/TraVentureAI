# Graph Report - TraVentureAI  (2026-10-29)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 81 nodes · 135 edges · 13 communities (4 shown, 9 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 14 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `f48bf95a`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- chat.py
- agentic_task
- DBHelper
- search_places
- ai_agent.py
- search_nearby
- maps.py

## God Nodes (most connected - your core abstractions)
1. `DBHelper` - 10 edges
2. `agentic_task()` - 9 edges
3. `search_places()` - 8 edges
4. `chat_endpoint()` - 6 edges
5. `_format_places_text()` - 6 edges
6. `search_nearby()` - 6 edges
7. `compute_route()` - 6 edges
8. `page_tasks()` - 5 edges
9. `save_contacts()` - 5 edges
10. `ChatRequest` - 4 edges

## Surprising Connections (you probably didn't know these)
- `get_directions()` --calls--> `compute_route()`  [EXTRACTED]
  ai_agent.py → providers/maps.py
- `chat_endpoint()` --calls--> `agentic_task()`  [EXTRACTED]
  backend/routers/chat.py → ai_agent.py
- `main()` --indirect_call--> `page_tasks()`  [INFERRED]
  app.py → pages/save_tasks.py
- `main()` --indirect_call--> `page_dashboard()`  [INFERRED]
  app.py → pages/dashboard.py
- `page_tasks()` --calls--> `agentic_task()`  [EXTRACTED]
  pages/save_tasks.py → ai_agent.py

## Import Cycles
- None detected.

## Communities (13 total, 9 thin omitted)

### Community 0 - "chat.py"
Cohesion: 0.16
Nodes (5): health_check(), chat_endpoint(), ChatMessage, ChatRequest, ChatResponse

### Community 1 - "agentic_task"
Cohesion: 0.30
Nodes (6): agentic_task(), generate_itinerary(), outer_trip(), main(), page_dashboard(), page_tasks()

### Community 4 - "search_places"
Cohesion: 0.38
Nodes (5): find_hotels(), find_places(), find_restaurants(), _format_places_text(), search_places()

### Community 6 - "search_nearby"
Cohesion: 0.40
Nodes (3): find_nearby(), _normalize_place(), search_nearby()

## Knowledge Gaps
- **9 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `DBHelper` connect `DBHelper` to `agentic_task`?**
  _High betweenness centrality (0.131) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `chat_endpoint()` (e.g. with `ChatRequest` and `ChatResponse`) actually correct?**
  _`chat_endpoint()` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Why does `agentic_task()` connect `agentic_task` to `chat.py`, `ai_agent.py`?**
  _High betweenness centrality (0.076) - this node is a cross-community bridge._
- **Why does `chat_endpoint()` connect `chat.py` to `agentic_task`?**
  _High betweenness centrality (0.051) - this node is a cross-community bridge._