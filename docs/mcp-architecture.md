# The Model Context Protocol (MCP)

This project heavily utilizes the Model Context Protocol (MCP). MCP is an open standard that standardizes how AI models interface with data sources and tools.

## Why MCP?

Before MCP, if you wanted an LLM to search the web, you had to write custom Python code inside your agent loop to call a web-scraping API. If you wanted it to read GitHub, you had to write custom GitHub API code inside the agent. This led to massive, bloated agents that were hard to maintain.

**MCP standardizes this.**

With MCP, data sources are decoupled into standalone "Servers". Each server exposes a standardized JSON-RPC interface over HTTP or Stdio. 

## How it works in this project

In the `config.yaml`, we define our servers:

```yaml
servers:
  web: { transport: streamable_http, url: http://127.0.0.1:8001/mcp }
  github: { transport: streamable_http, url: http://127.0.0.1:8002/mcp }
  knowledge: { transport: streamable_http, url: http://127.0.0.1:8003/mcp }
```

When the `mcp_client` connects to `http://127.0.0.1:8001/mcp`, it sends a `ListToolsRequest`. 
The Web server replies: *"I have `search_web` and `fetch_webpage`"*.

The client passes these tools directly to the Groq LLM as OpenAI-compatible function schemas. When the LLM decides to use `search_web`, the `mcp_client` translates that back into an MCP `CallToolRequest` and sends it to the server.

> [!TIP]
> This means you can add completely new capabilities to the agent (like reading JIRA tickets or querying a Postgres database) by simply spinning up a new MCP server and adding its URL to `config.yaml`. The agent will automatically discover and use it!
