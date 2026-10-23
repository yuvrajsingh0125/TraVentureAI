# Graph Report - TraVentureAI  (2026-10-24)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 42 nodes · 68 edges · 10 communities (0 shown, 10 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 7 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c94c9c59`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- DBHelper
- ai_agent.py
- app.py
- save_tasks.py

## God Nodes (most connected - your core abstractions)
1. `DBHelper` - 10 edges
2. `agentic_task()` - 7 edges
3. `save_contacts()` - 5 edges
4. `page_tasks()` - 5 edges
5. `main()` - 4 edges
6. `page_dashboard()` - 4 edges
7. `generate_itinerary()` - 3 edges
8. `outer_trip()` - 2 edges

## Surprising Connections (you probably didn't know these)
- `main()` --indirect_call--> `page_tasks()`  [INFERRED]
  app.py → pages/save_tasks.py
- `main()` --indirect_call--> `page_dashboard()`  [INFERRED]
  app.py → pages/dashboard.py
- `page_tasks()` --calls--> `agentic_task()`  [EXTRACTED]
  pages/save_tasks.py → ai_agent.py

## Import Cycles
- None detected.

## Communities (10 total, 10 thin omitted)

## Knowledge Gaps
- **10 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `DBHelper` connect `DBHelper` to `app.py`, `databases.py`?**
  _High betweenness centrality (0.256) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `save_contacts()` (e.g. with `.save_many()` and `.select_collection()`) actually correct?**
  _`save_contacts()` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Why does `save_contacts()` connect `DBHelper` to `ai_agent.py`, `databases.py`?**
  _High betweenness centrality (0.040) - this node is a cross-community bridge._
- **Why does `page_tasks()` connect `save_tasks.py` to `app.py`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._