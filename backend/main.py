from __future__ import annotations
import asyncio
import os, uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from prometheus_client import Counter, Histogram, generate_latest
from starlette.responses import Response
from mcp_client.client import MCPResearchClient
from agent.graph import build_research_graph
from backend.storage import get_research_session, list_research_history, save_research_session
from backend.pdf_export import generate_research_pdf

REQUESTS = Counter("research_requests_total", "Research requests")
FAILURES = Counter("research_failures_total", "Research failures")
TOOL_CALLS = Counter("mcp_tool_calls_total", "MCP tool calls", ["server", "tool", "status"])
TOOL_LATENCY = Histogram("mcp_tool_latency", "MCP tool call latency", ["server", "tool"])

reports: dict[str, dict] = {}
jobs: dict[str, dict] = {}
active_topics: dict[str, str] = {}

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


def _job_payload(job: dict) -> dict:
    """Return a JSON-safe public snapshot; never expose the live MCP client."""
    return {k: v for k, v in job.items() if k != "_client" and k != "_task"}


def _update_job_trace(job: dict) -> None:
    client = job.get("_client")
    if client is not None:
        job["trace"] = client.trace.dump()


async def _run_job(job_id: str, topic: str) -> None:
    job = jobs[job_id]
    job["status"] = "running"
    job["progress"]["status"] = "running"
    try:
        async with MCPResearchClient(timeout=MCP_TIMEOUT) as client:
            job["_client"] = client

            def on_event(event: dict) -> None:
                job["progress"]["events"].append(event)
                if event.get("type") == "agent":
                    job["progress"]["agents"][event["agent"]] = event
                    job["progress"]["current_agent"] = event["agent"]
                elif event.get("type") == "node":
                    job["progress"]["current_node"] = event["node"]
                _update_job_trace(job)

            graph = build_research_graph(client, on_event=on_event)
            state: dict = {"request": topic}
            async for update in graph.astream(state, stream_mode="updates"):
                for node, delta in update.items():
                    if isinstance(delta, dict):
                        state.update(delta)
                    job["progress"]["completed_nodes"].append(node)
                    job["progress"]["current_node"] = node
                job["state"] = state
                _update_job_trace(job)

            job["state"] = state
            job["trace"] = client.trace.dump()
            for event in client.trace.events:
                TOOL_CALLS.labels(event.server, event.tool, event.status).inc()
                TOOL_LATENCY.labels(event.server, event.tool).observe(event.duration_ms / 1000)
            job["status"] = "completed"
            job["timestamp"] = job.get("timestamp") or __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
            job["progress"]["status"] = "completed"
            reports[job_id] = job
            save_research_session(job)
    except asyncio.CancelledError:
        job["status"] = "cancelled"
        job["progress"]["status"] = "cancelled"
        job["error"] = "Research job cancelled."
        raise
    except Exception as exc:
        FAILURES.inc()
        job["status"] = "failed"
        job["progress"]["status"] = "failed"
        job["error"] = str(exc)
        job["state"] = {**job.get("state", {}), "execution_status": "failed", "errors": [str(exc)]}
    finally:
        _update_job_trace(job)
        if active_topics.get(topic) == job_id:
            del active_topics[topic]
        job.pop("_client", None)
        job.pop("_task", None)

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


@app.post("/api/research/jobs", status_code=202)
async def create_research_job(body: ResearchRequest):
    """Start a non-blocking research job for polling clients."""
    existing_id = active_topics.get(body.topic)
    if existing_id and existing_id in jobs:
        return _job_payload(jobs[existing_id])

    REQUESTS.inc()
    job_id = str(uuid.uuid4())
    job = {
        "id": job_id,
        "topic": body.topic,
        "status": "pending",
        "state": {"request": body.topic, "execution_status": "pending", "agent_logs": [], "evidence": [], "errors": []},
        "trace": [],
        "progress": {"status": "pending", "current_node": None, "current_agent": None, "completed_nodes": [], "agents": {}, "events": []},
        "error": None,
        "approval_required": True,
        "approved": None,
    }
    jobs[job_id] = job
    active_topics[body.topic] = job_id
    task = asyncio.create_task(_run_job(job_id, body.topic), name=f"research-{job_id}")
    job["_task"] = task
    return _job_payload(job)


@app.get("/api/research/jobs/{research_id}")
async def research_job_status(research_id: str):
    job = jobs.get(research_id) or reports.get(research_id)
    if not job:
        raise HTTPException(404, "Research job not found")
    _update_job_trace(job)
    return _job_payload(job)

@app.get("/api/research/history")
async def research_history():
    sessions, errors = list_research_history()
    return {"sessions": sessions, "errors": errors}


@app.get("/api/research/{research_id}")
async def get_research_by_id(research_id: str):
    item = reports.get(research_id) or get_research_session(research_id)
    if not item:
        raise HTTPException(404, "Research request not found")
    return item


@app.get("/api/research/{research_id}/pdf")
async def export_research_pdf(research_id: str):
    item = reports.get(research_id) or get_research_session(research_id)
    if not item:
        raise HTTPException(404, "Research request not found")
    if item.get("status") != "completed" and not item.get("state", {}).get("report"):
        raise HTTPException(400, "Research report is not completed yet")
    try:
        pdf_bytes = generate_research_pdf(item)
    except Exception as exc:
        raise HTTPException(500, f"PDF generation failed: {exc}") from exc
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="research_{research_id}.pdf"'},
    )


@app.post("/api/research/{research_id}/approval")
async def approval(research_id: str, body: Approval):
    item = reports.get(research_id) or get_research_session(research_id)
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
            item["trace"] = item.get("trace", []) + client.trace.dump()
        if "error" in result:
            raise HTTPException(502, f"Workspace MCP save failed: {result['error']}")
        item["save_result"] = result
    item["approved"] = body.approved
    reports[research_id] = item
    save_research_session(item)
    return item

@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type="text/plain")


def _eval_dir():
    from pathlib import Path
    return Path(os.getenv("DATA_DIR", "data")).resolve() / "evaluations"


def _eval_status(metrics: dict) -> str:
    ragas = metrics.get("ragas", {})
    deepeval = metrics.get("deepeval", {})
    all_eval_vals = [*ragas.values(), *deepeval.values()]
    if all_eval_vals and all(isinstance(v, (int, float)) for v in all_eval_vals):
        return "complete"
    if any(isinstance(v, (int, float)) for v in [metrics.get("source_hit_rate"), *all_eval_vals]):
        return "partial"
    return "unavailable"


@app.get("/api/evaluations")
async def list_evaluations():
    import json
    eval_dir = _eval_dir()
    if not eval_dir.exists():
        return {"runs": [], "errors": []}
    runs = []
    errors = []
    for p in sorted(eval_dir.glob("eval_*.json"), reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            metrics = data.get("metrics", {})
            runs.append({
                "id": p.stem,
                "filename": p.name,
                "timestamp": data.get("timestamp", ""),
                "model": data.get("model", ""),
                "embedding_model": data.get("embedding_model", ""),
                "dataset_size": data.get("dataset_size", len(data.get("samples", []))),
                "status": _eval_status(metrics),
                "metrics": metrics,
            })
        except Exception as exc:
            errors.append({"filename": p.name, "error": str(exc)})
    return {"runs": runs, "errors": errors}


@app.post("/api/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    import re
    from pathlib import Path
    filename = Path(file.filename or "").name
    ext = Path(filename).suffix.lower()
    if ext not in {".pdf", ".md", ".txt"}:
        raise HTTPException(400, "Only .pdf, .md, and .txt files are supported")
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(filename).stem).strip("_") or "document"
    safe_name = f"{stem}{ext}"
    docs_dir = Path(os.getenv("DATA_DIR", "data")).resolve() / "documents"
    docs_dir.mkdir(parents=True, exist_ok=True)
    target = docs_dir / safe_name
    target.write_bytes(await file.read())
    async with MCPResearchClient(timeout=MCP_TIMEOUT) as client:
        res = await client.call_tool("knowledge", "ingest_document", {"document_id": stem})
    if "error" in res:
        raise HTTPException(502, f"Ingestion failed: {res['error']}")
    return {"filename": safe_name, "document_id": stem, "ingestion": res.get("content", [])}


@app.get("/api/evaluations/{run_id}")
async def get_evaluation(run_id: str):
    import json, re
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise HTTPException(400, "Invalid evaluation run ID")
    target = _eval_dir() / f"{run_id}.json"
    if not target.exists():
        raise HTTPException(404, "Evaluation run not found")
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except Exception as exc:
        raise HTTPException(422, f"Malformed evaluation file: {exc}") from exc
    data["id"] = run_id
    data["filename"] = target.name
    data["status"] = _eval_status(data.get("metrics", {}))
    return data


from pathlib import Path as _Path
from fastapi.staticfiles import StaticFiles as _StaticFiles

_dist_dir = _Path(__file__).resolve().parents[1] / "frontend" / "dist"
if _dist_dir.exists():
    app.mount("/", _StaticFiles(directory=str(_dist_dir), html=True), name="frontend")
