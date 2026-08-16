# The Agent Workflow

When a user submits a research question (e.g., *"Compare React and Vue"*), the LangGraph agent executes a strict, 3-step state machine. 

## Step 1: Planning (`planner.py`)

| Phase | Description |
| :--- | :--- |
| **1. Entity Extraction** | The LLM reads the user's question and extracts the core entities (e.g., `["React", "Vue"]`). |
| **2. Tool Selection** | The LLM looks at the list of available MCP tools and decides which ones to call. For example, it might select `search_repositories` for React and `search_repositories` for Vue. |
| **3. Fallback Logic** | If the LLM makes a mistake, the planner has smart fallbacks to ensure both the Web and GitHub MCPs are always queried for the extracted entities. |

## Step 2: Investigation (Iteration Loop)

- **Execution**: The MCP Client sends the tool requests to the respective MCP servers (e.g., hitting the GitHub API).
- **Evidence Collection**: The responses (JSON, HTML text, etc.) are returned and appended to the agent's `ResearchState` under the `evidence` list.
- **Looping**: Currently, the agent does 2 iterations. Iteration 0 does broad searches. Iteration 1 does deeper dives (e.g., searching for documentation or news).

## Step 3: Synthesis (`synthesizer.py`)

1. **Reading Evidence**: The LLM is provided with the user's original objective and all the raw text gathered in the `evidence` list.
2. **Format Detection**: The code detects if the question is a comparison, a how-to guide, or a general question, and adapts the prompt accordingly.
3. **Report Generation**: The LLM writes the final report based **only** on the evidence provided.

> [!IMPORTANT]
> ## Step 4: Human Approval
> The report is sent to the React frontend. The agent pauses. If the user clicks **Approve**, the backend calls the Workspace MCP to save the document to the `data/workspace/` folder.
