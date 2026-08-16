# System Architecture

MCP ResearchOS is built on a clean separation of concerns. Instead of building a monolithic AI agent that knows how to search the web, read GitHub, and save files, we separated the **"Brain"** from the **"Hands"**.

## The Two Halves of the System

### 1. The Brain (LangGraph Agent + Groq LLM)
Located in the `agent/` directory, the Brain is responsible for:

- Understanding the user's question.
- Formulating a research plan (`planner.py`).
- Deciding which tools to use to gather evidence.
- Reading the evidence and writing the final report (`synthesizer.py`).

> [!IMPORTANT]
> **Crucially, the Brain has no hardcoded API integrations.** It doesn't know *how* to search the web or talk to GitHub. It just knows how to ask the MCP Servers to do it.

### 2. The Hands (MCP Servers)
Located in the `mcp_servers/` directory, these are 4 independent, microservice-like Python applications. They use the **Model Context Protocol (MCP)** to expose their capabilities to the Brain.

| Server | Capabilities |
| :--- | :--- |
| **Web MCP** | Searches DuckDuckGo/Yahoo and scrapes HTML. |
| **GitHub MCP** | Talks to the official GitHub API. |
| **Knowledge MCP** | Reads local `.md`, `.txt`, and `.pdf` files. |
| **Workspace MCP** | Persists final reports to the local disk. |

## How They Connect (The MCP Client)

The `mcp_client/` directory contains the bridge. 

1. When the backend starts, the client connects to all 4 MCP servers over HTTP/SSE. 
2. It asks each server: *"What tools do you have?"*
3. It then passes that list of tools to the Brain. 

> [!TIP]
> This is why the architecture is extremely extensible: **If you want to add a new capability (e.g., querying a SQL database), you just write a new MCP server. The Brain will automatically discover it and start using it without you having to rewrite the agent logic!**
