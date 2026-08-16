<div align="center">
  <img src="https://img.shields.io/badge/Model%20Context%20Protocol-Ready-51cf66?style=for-the-badge" alt="MCP Ready" />
  <img src="https://img.shields.io/badge/Agentic-Research-339af0?style=for-the-badge" alt="Agentic Research" />
  <img src="https://img.shields.io/badge/LLM-Powered-ff6b6b?style=for-the-badge" alt="LLM Powered" />
</div>

<br/>

# 🧠 MCP ResearchOS

**An intelligent, agentic research workspace powered by the Model Context Protocol (MCP) and Groq/Ollama LLMs.**

Traditional LLMs answer questions based purely on their static, outdated training data—leading to hallucinations and stale facts. **MCP ResearchOS fixes this.** 

Instead of guessing, the central AI agent acts as a "brain" that uses **four independent MCP servers** as its "hands and eyes" to dynamically gather real-time evidence from the live web, GitHub, and your local knowledge base before writing its report.

---

## 🏗 Architecture

For a deep dive into the system's design, please see our detailed documentation:
- [General Architecture](docs/architecture.md)
- [MCP Integration Details](docs/mcp-architecture.md)
- [Agent Workflow](docs/agent-workflow.md)
- [Security Model](docs/security.md)

The system is built on a clean architectural boundary. The LLM Agent never imports functions directly; it discovers and invokes capabilities over MCP.

```mermaid
flowchart LR
    User([User Request]) --> Agent[Research Agent]
    Agent --> MCPClient[MCP Client]
    
    MCPClient -- "Discovers Tools" --> Web[🌐 Web MCP]
    MCPClient -- "Discovers Tools" --> GH[🐙 GitHub MCP]
    MCPClient -- "Discovers Tools" --> KB[📚 Knowledge MCP]
    MCPClient -- "Discovers Tools" --> WS[💾 Workspace MCP]
    
    Web -.-> Evidence
    GH -.-> Evidence
    KB -.-> Evidence
    
    Evidence -.-> Synth[Synthesizer]
    Synth --> Report[Final Report]
    Report -.-> WS
```

### The 4 Built-In MCP Servers

1. 🌐 **Web MCP (Port 8001)**: Live web search (DuckDuckGo/Yahoo) and full-page HTML fetching.
2. 🐙 **GitHub MCP (Port 8002)**: Real-time repository stats, code search, and commit history.
3. 📚 **Knowledge MCP (Port 8003)**: Search and summarize local documents (`.pdf`, `.md`, `.txt` placed in `data/documents/`).
4. 💾 **Workspace MCP (Port 8004)**: Persist generated reports, tasks, and notes securely to local JSON storage.

---

## ✨ Features

- **Fully Dynamic Planning**: Ask *any* question (comparisons, how-to guides, technical explainers). The agent extracts the actual entities you care about and tailors its search strategy.
- **Zero-Latency Direct Answers**: For simple or general-knowledge questions, the agent intelligently bypasses external MCP research entirely, instantly answering from its own internal LLM knowledge.
- **Smart Adaptive Formatting**: The report format changes automatically based on the question (e.g., generating comparison tables for "X vs Y" questions, or step-by-step guides for "how-to" questions).
- **Human in the Loop**: Reports are drafted and presented to you for review. Once approved, the Workspace MCP commits them to disk.
- **Transparent Evidence**: Every claim is backed by a trace of exact tool calls (e.g., `GitHub MCP.get_repository`).

---

## 🚀 Quick Start

### 1. Prerequisites
- Python 3.10+
- Node.js 18+
- Get a free [Groq API Key](https://console.groq.com/keys) for ultra-fast LLM inference.
- Get a [GitHub Personal Access Token](https://github.com/settings/tokens) (Optional, but highly recommended to avoid rate limits).

### 2. Environment Setup

Create a `.env` file in the root directory (or copy `.env.example`):

```env
# Groq configuration (Fast inference)
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=llama-3.3-70b-versatile
GROQ_TIMEOUT_SECONDS=30

# GitHub integration
GITHUB_TOKEN=your_github_token

# Application settings
MCP_TIMEOUT_SECONDS=30
DATA_DIR=./data
ALLOWED_DOCUMENT_TYPES=.md,.txt,.pdf,.json
```

### 3. Launching the Stack

**Automated Setup (Windows):**
```powershell
cd frontend
npm install
cd ..
.\run.bat
```

**Automated Setup (macOS/Linux):**
```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cd frontend && npm install && cd ..
python run_all.py
```

*This will automatically launch all 4 MCP servers, the FastAPI backend (port 8015), and the React frontend (port 5173) simultaneously.*

---

## 💡 How to Use

1. Open `http://localhost:5173` in your browser.
2. Enter a research prompt:
   - *"Compare Kubernetes and Docker"*
   - *"How to deploy a FastAPI application"*
   - *"What are the key features of React 19?"*
3. Watch the **Control Center** as the agent plans the research, discovers tools, and fetches live data.
4. Review the final report and click **Approve** to save it via the Workspace MCP.

---

## 📚 Adding Local Knowledge

To allow the agent to research your proprietary documents:
1. Place `.pdf`, `.txt`, or `.md` files into the `data/documents/` directory.
2. The agent will automatically discover them via the **Knowledge MCP** during the research phase.

---

## 🛠 Testing & Development

Run the test suite:
```powershell
pytest -q
```

To run services individually (for debugging):
```powershell
python -m mcp_servers.web.server
python -m mcp_servers.github.server
python -m mcp_servers.knowledge.server
python -m mcp_servers.workspace.server
uvicorn backend.main:app --reload --port 8015
npm run dev --prefix frontend
```


<img width="1273" height="855" alt="image" src="https://github.com/user-attachments/assets/8aab6169-7e24-4a67-a48e-f6c4201f9dbd" />

