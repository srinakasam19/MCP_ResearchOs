from __future__ import annotations

import json
import pytest

from agent.agents.critic_agent import run_critic_agent
from agent.agents.github_agent import run_github_agent
from agent.agents.knowledge_agent import run_knowledge_agent
from backend.pdf_export import _clean_text


@pytest.mark.asyncio
async def test_irrelevant_rag_evidence_filtered(monkeypatch):
    async def fake_json(self, system, user):
        return {"relevant": True, "query": "LangGraph vs CrewAI"}

    class LowScoreMCP:
        async def call_tool(self, server, tool, arguments):
            return {
                "content": [
                    json.dumps([
                        {
                            "chunk_id": "policy::chunk_0",
                            "document_id": "policy",
                            "filename": "company_remote_work_policy.md",
                            "page": None,
                            "score": 0.18,
                            "text": "Remote work policy.",
                        }
                    ])
                ]
            }

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    caps = {"knowledge": {"status": "connected"}}
    res = await run_knowledge_agent(LowScoreMCP(), {"objective": "LangGraph vs CrewAI", "entities": ["LangGraph"]}, caps, 0, set())
    assert res["findings"] == []


@pytest.mark.asyncio
async def test_critic_flags_unsupported_entity_claims(monkeypatch):
    async def fake_json(self, system, user):
        return None

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    evidence = [
        {"server": "web", "tool": "search_web", "arguments": {"query": "LangGraph"}, "output_summary": "LangGraph info 1"},
        {"server": "github", "tool": "get_repository", "arguments": {"repo": "langgraph"}, "output_summary": "LangGraph info 2"},
    ]
    ver = await run_critic_agent({"objective": "Compare LangGraph and CrewAI", "entities": ["LangGraph", "CrewAI"]}, evidence, iteration=1, max_iterations=2)
    assert ver.sufficient is False
    assert any("CrewAI" in m for m in ver.missing_evidence)


@pytest.mark.asyncio
async def test_github_agent_without_token_uses_official_repo_and_skips_code_search(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    calls = []

    class FakeGH:
        async def call_tool(self, server, tool, arguments):
            calls.append((tool, arguments))
            return {"content": [json.dumps({"full_name": "langchain-ai/langgraph", "stargazers_count": 100})]}

    caps = {"github": {"status": "connected"}}
    res0 = await run_github_agent(FakeGH(), {"objective": "LangGraph", "entities": ["LangGraph"]}, caps, 0, set())
    assert calls[0][0] == "get_repository"
    assert calls[0][1] == {"owner": "langchain-ai", "repo": "langgraph"}
    assert len(res0["findings"]) == 1

    calls.clear()
    await run_github_agent(FakeGH(), {"objective": "OtherTool", "entities": ["OtherTool"]}, caps, 1, set())
    assert calls == []  # search_code skipped when GITHUB_TOKEN is missing


def test_pdf_unicode_hyphen_normalization():
    assert _clean_text("multi\u2011agent side\u2011by\u2011side") == "multi-agent side-by-side"
