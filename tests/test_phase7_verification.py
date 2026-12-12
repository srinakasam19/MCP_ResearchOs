from __future__ import annotations

import pytest

from agent.agents.critic_agent import run_critic_agent
from agent.agents.planner_agent import run_planner_agent
from agent.synthesizer import synthesize


@pytest.mark.asyncio
async def test_mcp_acronym_disambiguated_to_model_context_protocol(monkeypatch):
    async def fake_json(self, system, user):
        return None

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    plan = await run_planner_agent("Compare LangGraph and CrewAI for MCP support", {"web": {"status": "connected"}})
    assert "Model Context Protocol" in plan.objective
    assert "Microsoft Cloud Platform" not in plan.objective


@pytest.mark.asyncio
async def test_critic_flags_missing_source_urls_and_archived_repo(monkeypatch):
    async def fake_json(self, system, user):
        return None

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)

    # Missing URLs
    ev_no_url = [
        {"server": "web", "tool": "search_web", "arguments": {"query": "AutoGen"}, "output_summary": "AutoGen summary without url"},
        {"server": "github", "tool": "get_repository", "arguments": {"repo": "autogen"}, "output_summary": 'AutoGen "archived": true'},
    ]
    ver = await run_critic_agent({"objective": "Compare AutoGen", "entities": ["AutoGen"]}, ev_no_url, iteration=1, max_iterations=2)
    assert ver.sufficient is False
    assert any("No source URLs" in m for m in ver.missing_evidence)
    assert any("Archived repository detected" in c for c in ver.contradictions)


@pytest.mark.asyncio
async def test_synthesizer_prompt_enforces_feature_matrix_and_urls(monkeypatch):
    captured = {}

    async def fake_text(self, system, user):
        captured["system"] = system
        return "Verified Report " * 50

    monkeypatch.setattr("agent.ollama.GroqClient.text", fake_text)
    ev = [{"server": "web", "tool": "search_web", "arguments": {"query": "LangGraph"}, "output_summary": "https://langchain-ai.github.io/langgraph/"}]
    report = await synthesize({"objective": "Compare LangGraph and CrewAI", "entities": ["LangGraph", "CrewAI"]}, ev, [])
    assert "Verified Report" in report
    assert "Model Context Protocol" in captured["system"]
    assert "LIMITATIONS & UNVERIFIED CLAIMS" in captured["system"]
    assert "Official integration" in captured["system"]
