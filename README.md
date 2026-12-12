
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

---

## Known Limitations

- PDF export normalizes non-Latin-1 Unicode characters for standard Helvetica font compatibility.
- `ragas` / `deepeval` are optional (`[project.optional-dependencies] eval`) and have `langchain-core` version constraints if installed alongside `langgraph`.
- Interactive browser UI clicks are not covered by automated Playwright tests.
