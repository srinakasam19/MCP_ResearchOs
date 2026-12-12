from __future__ import annotations

import asyncio
import pytest

from agent.agents.critic_agent import run_critic_agent
from agent.agents.github_agent import run_github_agent
from agent.agents.knowledge_agent import run_knowledge_agent
from agent.agents.planner_agent import ExecutionPlan, run_planner_agent
from agent.agents.web_agent import run_web_agent
from agent.graph import build_research_graph


class FakeMCPClient:
    def __init__(self, fail_server: str | None = None, delay: float = 0.0):
        self.fail_server = fail_server
        self.delay = delay
        self.calls: list[tuple[str, str, dict]] = []

    async def discover(self) -> dict:
        return {
            "web": {"status": "connected", "tools": [{"name": "search_web"}, {"name": "search_news"}]},
            "github": {"status": "connected", "tools": [{"name": "search_repositories"}, {"name": "search_code"}]},
            "knowledge": {"status": "connected", "tools": [{"name": "search_documents"}]},
        }

    async def call_tool(self, server: str, tool: str, arguments: dict) -> dict:
        if self.delay:
            await asyncio.sleep(self.delay)
        self.calls.append((server, tool, arguments))
        if self.fail_server == server:
            raise RuntimeError(f"Simulated failure on {server}")
        return {"content": [f"Result from {server}.{tool} for {arguments}"]}


@pytest.mark.asyncio
async def test_1_planner_produces_valid_execution_plan(monkeypatch):
    async def fake_json(self, system, user):
        return {"required_agents": ["web", "github"]}

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    plan = await run_planner_agent("Compare FastAPI and Litestar", {"web": {"status": "connected"}, "github": {"status": "connected"}})
    assert isinstance(plan, ExecutionPlan)
    assert plan.requires_research is True
    assert "web" in plan.required_agents
    assert "github" in plan.required_agents


@pytest.mark.asyncio
async def test_2_web_agent_uses_web_mcp_tools():
    client = FakeMCPClient()
    caps = await client.discover()
    res = await run_web_agent(client, {"objective": "FastAPI", "entities": ["FastAPI"]}, caps, 0, set())
    assert len(res["findings"]) == 1
    assert res["findings"][0]["server"] == "web"
    assert res["findings"][0]["tool"] == "search_web"


@pytest.mark.asyncio
async def test_3_github_agent_uses_github_mcp_tools():
    client = FakeMCPClient()
    caps = await client.discover()
    res = await run_github_agent(client, {"objective": "FastAPI", "entities": ["FastAPI"]}, caps, 0, set())
    assert len(res["findings"]) == 1
    assert res["findings"][0]["server"] == "github"
    assert res["findings"][0]["tool"] == "search_repositories"


@pytest.mark.asyncio
async def test_4_knowledge_agent_uses_knowledge_mcp_tools(monkeypatch):
    async def fake_json(self, system, user):
        return None

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    client = FakeMCPClient()
    caps = await client.discover()
    res = await run_knowledge_agent(client, {"objective": "Remote work policy", "entities": ["policy"]}, caps, 0, set())
    assert len(res["findings"]) == 1
    assert res["findings"][0]["server"] == "knowledge"
    assert res["findings"][0]["tool"] == "semantic_search"


@pytest.mark.asyncio
async def test_5_independent_agents_execute_concurrently(monkeypatch):
    async def fake_json(self, system, user):
        return None

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    client = FakeMCPClient(delay=0.05)
    caps = await client.discover()
    plan = {"objective": "FastAPI", "entities": ["FastAPI"]}
    seen = set()
    start = asyncio.get_running_loop().time()
    await asyncio.gather(
        run_web_agent(client, plan, caps, 0, seen),
        run_github_agent(client, plan, caps, 0, seen),
        run_knowledge_agent(client, plan, caps, 0, seen),
    )
    elapsed = asyncio.get_running_loop().time() - start
    assert elapsed < 0.14
    assert len(client.calls) >= 3


@pytest.mark.asyncio
async def test_6_critic_identifies_insufficient_evidence(monkeypatch):
    async def fake_json(self, system, user):
        return None  # Trigger deterministic fallback

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    ver = await run_critic_agent({"objective": "Test"}, [], iteration=1, max_iterations=2)
    assert ver.sufficient is False
    assert ver.needs_more_research is True
    assert ver.missing_evidence


@pytest.mark.asyncio
async def test_7_research_retry_respects_max_iterations(monkeypatch):
    async def fake_json(self, system, user):
        if "research critic" in system.lower():
            return {"sufficient": False, "needs_more_research": True, "missing_evidence": ["more"]}
        return None

    async def fake_text(self, system, user):
        return "Synthesized report " * 20

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    monkeypatch.setattr("agent.ollama.GroqClient.text", fake_text)

    client = FakeMCPClient()
    graph = build_research_graph(client, max_iterations=2)
    state = await graph.ainvoke({"request": "Compare FastAPI and Django"})
    assert state["iteration"] == 2
    assert state["execution_status"] == "completed"


@pytest.mark.asyncio
async def test_8_report_writer_receives_merged_findings(monkeypatch):
    captured = {}

    async def fake_json(self, system, user):
        return None

    async def fake_synthesize(plan, evidence, errors=None):
        captured["evidence"] = evidence
        return "Final Report"

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    monkeypatch.setattr("agent.graph.synthesize", fake_synthesize)

    client = FakeMCPClient()
    graph = build_research_graph(client, max_iterations=1)
    state = await graph.ainvoke({"request": "Compare FastAPI and Flask"})
    assert state["report"] == "Final Report"
    assert len(captured["evidence"]) == state["coverage"]
    assert state["coverage"] >= 3


@pytest.mark.asyncio
async def test_9_agent_failure_does_not_crash_graph(monkeypatch):
    async def fake_json(self, system, user):
        return None

    async def fake_text(self, system, user):
        return "Partial report " * 20

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    monkeypatch.setattr("agent.ollama.GroqClient.text", fake_text)

    client = FakeMCPClient(fail_server="github")
    graph = build_research_graph(client, max_iterations=1)
    state = await graph.ainvoke({"request": "Compare FastAPI and Flask"})
    assert state["execution_status"] == "completed"
    assert any("github_agent" in e for e in state["errors"])
    assert len(state["web_findings"]) >= 1


@pytest.mark.asyncio
async def test_10_existing_research_workflow_remains_functional(monkeypatch):
    async def fake_json(self, system, user):
        return None

    async def fake_text(self, system, user):
        return "Complete report " * 20

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    monkeypatch.setattr("agent.ollama.GroqClient.text", fake_text)

    client = FakeMCPClient()
    state = await build_research_graph(client).ainvoke({"request": "What is LangGraph?"})
    for key in ("request", "capabilities", "plan", "actions", "evidence", "report", "coverage", "iteration", "errors"):
        assert key in state
    assert isinstance(state["report"], str) and len(state["report"]) > 0


@pytest.mark.asyncio
async def test_11_mcp_client_session_opened_and_closed_in_same_task(monkeypatch):
    from contextlib import asynccontextmanager
    from mcp_client.client import MCPResearchClient

    task_records: list[tuple[str, asyncio.Task | None]] = []

    @asynccontextmanager
    async def fake_streamable_http(url):
        enter_task = asyncio.current_task()
        task_records.append(("enter", enter_task))
        try:
            yield (None, None, None)
        finally:
            exit_task = asyncio.current_task()
            task_records.append(("exit", exit_task))
            assert enter_task is exit_task

    class FakeSession:
        def __init__(self, *args):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def initialize(self):
            pass

        async def list_tools(self):
            return type("R", (), {"tools": []})()

        async def list_prompts(self):
            return type("R", (), {"prompts": []})()

        async def list_resources(self):
            return type("R", (), {"resources": []})()

        async def list_resource_templates(self):
            return type("R", (), {"resourceTemplates": []})()

        async def call_tool(self, tool, arguments):
            return type("R", (), {"content": [type("C", (), {"text": "ok"})()], "isError": False, "structuredContent": None})()

    monkeypatch.setattr("mcp_client.client.streamable_http_client", fake_streamable_http)
    monkeypatch.setattr("mcp_client.client.ClientSession", FakeSession)

    async with MCPResearchClient(timeout=5) as client:
        await asyncio.create_task(client.discover())
        await asyncio.gather(
            asyncio.create_task(client.call_tool("web", "search_web", {"query": "a"})),
            asyncio.create_task(client.call_tool("github", "search_repositories", {"query": "b"})),
        )

    assert len(task_records) >= 4
