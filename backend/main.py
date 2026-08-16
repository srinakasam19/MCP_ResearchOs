from __future__ import annotations
import os, uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from prometheus_client import Counter, Histogram, generate_latest
from starlette.responses import Response
from mcp_client.client import MCPResearchClient
from agent.graph import build_research_graph

REQUESTS = Counter("research_requests_total", "Research requests")
FAILURES = Counter("research_failures_total", "Research failures")
TOOL_CALLS = Counter("mcp_tool_calls_total", "MCP tool calls", ["server", "tool", "status"])
TOOL_LATENCY = Histogram("mcp_tool_latency", "MCP tool call latency", ["server", "tool"])

reports: dict[str, dict] = {}

MCP_TIMEOUT = int(os.getenv("MCP_TIMEOUT_SECONDS", "15"))

class ResearchRequest(BaseModel):
    topic: str = Field(min_length=8, max_length=2000)

class Approval(BaseModel):
    approved: bool

@asynccontextmanager
async def lifespan(app: FastAPI):
    # No persistent global client — each request gets its own fresh client.
    # This avoids anyio cancel-scope cross-task errors with streamable_http sessions.
    yield

async def run_research(topic: str):
    """Create a fresh MCP client per research call to avoid stale anyio session issues."""
    async with MCPResearchClient(timeout=MCP_TIMEOUT) as client:
        state = await build_research_graph(client).ainvoke({"request": topic})
        trace = client.trace.dump()
        for event in client.trace.events:
            TOOL_CALLS.labels(event.server, event.tool, event.status).inc()
            TOOL_LATENCY.labels(event.server, event.tool).observe(event.duration_ms / 1000)
        return state, trace

app = FastAPI(title="MCP ResearchOS", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5174",
                   "http://127.0.0.1:5173", "http://127.0.0.1:5174"],
    allow_methods=["*"],
    allow_headers=["*"]
)

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/api/mcp/servers")
async def servers():
    """Fresh client per discovery call — no stale sessions."""
    async with MCPResearchClient(timeout=MCP_TIMEOUT) as client:
        caps = await client.discover()
        trace = client.trace.dump()
    return {"servers": caps, "trace": trace}

@app.post("/api/research")
async def research(body: ResearchRequest):
    REQUESTS.inc()
    rid = str(uuid.uuid4())
    try:
        state, trace = await run_research(body.topic)
        reports[rid] = {
            "id": rid,
            "topic": body.topic,
            "state": state,
            "trace": trace,
            "approval_required": True,
            "approved": None
        }
        return reports[rid]
    except Exception as e:
        FAILURES.inc()
        import traceback; traceback.print_exc()
        raise HTTPException(502, f"Research workflow failed: {e}") from e

@app.post("/api/research/{research_id}/approval")
async def approval(research_id: str, body: Approval):
    item = reports.get(research_id)
    if not item:
        raise HTTPException(404, "Research request not found")
    if body.approved:
        async with MCPResearchClient(timeout=MCP_TIMEOUT) as client:
            result = await client.call_tool(
                "workspace",
                "create_document",
                {
                    "title": item["topic"],
                    "content": item["state"]["report"],
                    "metadata": {"research_id": research_id}
                }
            )
            item["trace"] += client.trace.dump()
        if "error" in result:
            raise HTTPException(502, f"Workspace MCP save failed: {result['error']}")
        item["save_result"] = result
    item["approved"] = body.approved
    return item

@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type="text/plain")
