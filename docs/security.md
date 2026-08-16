# Security and Boundaries

> [!NOTE]
> Because LLMs can be unpredictable, this system enforces strict security boundaries using the MCP architecture.

## 1. Network Boundaries

The LangGraph agent **never** makes external network requests itself. It is confined to generating text. All network requests (to the Web, to GitHub) are executed safely by the isolated MCP servers.

## 2. Tool Boundaries (Read vs Write)

During the Research Phase, the planner is strictly instructed to only use **Read** tools (e.g., `search_web`, `get_repository`). 

> [!WARNING]
> The **Write** tools (like `Workspace.create_document`) are explicitly filtered out during the research phase so the LLM cannot overwrite your files while it is "thinking". Write tools are only executed *after* the Human-in-the-Loop step, when the user explicitly clicks the "Approve" button.

## 3. Rate Limiting and Timeouts

| Component | Policy |
| :--- | :--- |
| **LLM Timeouts** | The Groq LLM calls are capped at 30 seconds. If the API hangs, the system falls back to a deterministic, non-LLM report generation to prevent locking up the UI. |
| **MCP Server Timeouts** | Connections to MCP servers use strict HTTP timeouts. Furthermore, cross-server concurrency is managed via Python `asyncio.Lock` mechanisms per-server to prevent Session race conditions. |

## 4. API Key Isolation

> [!IMPORTANT]
> The frontend (React) NEVER sees the `GROQ_API_KEY` or `GITHUB_TOKEN`. These are strictly loaded on the Python backend via the `.env` file.
