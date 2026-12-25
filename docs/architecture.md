# MCP ResearchOS 2.0 Architecture

## System Overview

```text
User
  │
  ▼
React + Vite Frontend (5173)
  ├── Research Workspace (Live job polling, MCP traces, approval)
  ├── Research History (Persisted sessions, search, Export PDF)
  └── Evaluation Dashboard (Read-only RAGAS / DeepEval / Retrieval metrics)
  │
  ▼
FastAPI Backend (8015) ──► Persistent Storage (data/research_history/*.json)
  │                    ──► PDF Export (backend/pdf_export.py via fpdf2)
  ▼
LangGraph Orchestrator (agent/graph.py)
  ├── 1. discover        ──► MCPResearchClient.discover()
  ├── 2. planner         ──► QuestionClassification + ExecutionPlan
  ├── 3. execute_agents  ──► asyncio.gather (Web, GitHub, Knowledge)
  ├── 4. merge_findings  ──► Deduplicated evidence + provenance
  ├── 5. critic          ──► ClaimVerification + completeness check (bounded retry)
  └── 6. synthesize      ──► Question-adaptive report generation
```

## MCP Servers (Streamable HTTP)

- **Web MCP (`8001`)**: `search_web`, `search_news`, `fetch_webpage`, `extract_article`
- **GitHub MCP (`8002`)**: `search_repositories`, `get_repository` (includes `archived` status), `get_repository_readme`, `get_recent_commits`, `search_code`, `get_issues`
- **Knowledge MCP (`8003`)**: `search_documents`, `read_document`, `summarize_document`, `ingest_document`, `ingest_all_documents`, `semantic_search` (FAISS `IndexFlatIP` + `all-MiniLM-L6-v2`)
- **Workspace MCP (`8004`)**: `create_document`, `update_document`, `list_documents`, `create_note`, `create_task`

## Offline Evaluation (`agent/evaluation/`)

- Evaluates `LocalRAGStore` retrieval (`source_hit_rate`, `avg_retrieval_score`) and synthesis using RAGAS & DeepEval with Groq adapters.
- Persists timestamped JSON and CSV reports to `data/evaluations/`.
