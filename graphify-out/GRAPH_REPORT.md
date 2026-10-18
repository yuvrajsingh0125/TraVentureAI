# Graph Report - TraVentureAI  (2026-10-18)

## Corpus Check
- Corpus is ~49,854 words - fits in a single context window. You may not need a graph.

## Summary
- 41 nodes · 67 edges · 8 communities (1 shown, 7 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 6 edges (avg confidence: 0.85)
- Token cost: 8,626 input · 1,288 output

## Community Hubs (Navigation)
- Agent Loop & Travel Tools
- Database Helper & CRUD
- Streamlit UI & Navigation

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

## Communities (8 total, 7 thin omitted)

### Community 0 - "Agent Loop & Travel Tools"
Cohesion: 0.40
Nodes (4): agentic_task(), generate_itinerary(), outer_trip(), page_tasks()

## Knowledge Gaps
- **7 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `DBHelper` connect `Database Helper & CRUD` to `Telephony & DB Infrastructure`, `Streamlit UI & Navigation`?**
  _High betweenness centrality (0.262) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `save_contacts()` (e.g. with `.save_many()` and `.select_collection()`) actually correct?**
  _`save_contacts()` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Why does `save_contacts()` connect `Database Helper & CRUD` to `Agent Loop & Travel Tools`, `Telephony & DB Infrastructure`?**
  _High betweenness centrality (0.040) - this node is a cross-community bridge._
- **Why does `page_tasks()` connect `Agent Loop & Travel Tools` to `Streamlit UI & Navigation`?**
  _High betweenness centrality (0.016) - this node is a cross-community bridge._