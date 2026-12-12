from __future__ import annotations

import json
import pytest

from agent.agents.knowledge_agent import run_knowledge_agent


class FakeKnowledgeMCP:
    def __init__(self, responses=None, fail=False):
        self.responses = responses or {}
        self.fail = fail
        self.calls: list[tuple[str, str, dict]] = []

    async def call_tool(self, server: str, tool: str, arguments: dict) -> dict:
        self.calls.append((server, tool, arguments))
        if self.fail and tool == "semantic_search":
            return {"error": "semantic_search unavailable"}
        if tool == "search_documents":
            return {"content": ["keyword fallback result"]}
        q = arguments.get("query", "")
        payload = self.responses.get(q, [])
        return {"content": [json.dumps(payload)]}


@pytest.mark.asyncio
async def test_relevant_retrieval_preserves_citation_metadata(monkeypatch):
    async def fake_json(self, system, user):
        return {"relevant": True, "query": "remote work policy"}

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    client = FakeKnowledgeMCP(
        responses={
            "remote work policy": [
                {
                    "chunk_id": "policy::chunk_0",
                    "document_id": "policy",
                    "filename": "company_remote_work_policy.md",
                    "page": 2,
                    "score": 0.89,
                    "text": "Employees may work remotely 3 days per week.",
                }
            ]
        }
    )
    caps = {"knowledge": {"status": "connected"}}
    res = await run_knowledge_agent(client, {"objective": "Remote work", "entities": ["policy"]}, caps, 0, set())
    assert len(res["findings"]) == 1
    meta = res["findings"][0]["metadata"]
    assert meta["filename"] == "company_remote_work_policy.md"
    assert meta["page"] == 2
    assert meta["chunk_id"] == "policy::chunk_0"
    assert meta["score"] == 0.89


@pytest.mark.asyncio
async def test_query_rewrite_and_single_bounded_retry(monkeypatch):
    calls = {"n": 0}

    async def fake_json(self, system, user):
        calls["n"] += 1
        if "rewrite" in system.lower():
            return {"query": "remote work guidelines"}
        return {"relevant": True, "query": "wfh"}

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    client = FakeKnowledgeMCP(
        responses={
            "wfh": [],
            "remote work guidelines": [
                {
                    "chunk_id": "policy::chunk_1",
                    "document_id": "policy",
                    "filename": "policy.md",
                    "page": None,
                    "score": 0.75,
                    "text": "Remote work guidelines.",
                }
            ],
        }
    )
    caps = {"knowledge": {"status": "connected"}}
    res = await run_knowledge_agent(client, {"objective": "Remote work", "entities": []}, caps, 0, set())
    assert len(client.calls) == 2
    assert len(res["findings"]) == 1
    assert res["findings"][0]["metadata"]["chunk_id"] == "policy::chunk_1"


@pytest.mark.asyncio
async def test_empty_retrieval_handled_gracefully(monkeypatch):
    async def fake_json(self, system, user):
        return None

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    client = FakeKnowledgeMCP(responses={})
    caps = {"knowledge": {"status": "connected"}}
    res = await run_knowledge_agent(client, {"objective": "Unknown topic", "entities": []}, caps, 0, set())
    assert res["findings"] == []
    assert res["errors"] == []


@pytest.mark.asyncio
async def test_mcp_error_falls_back_to_keyword_search(monkeypatch):
    async def fake_json(self, system, user):
        return None

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    client = FakeKnowledgeMCP(fail=True)
    caps = {"knowledge": {"status": "connected"}}
    res = await run_knowledge_agent(client, {"objective": "LangGraph", "entities": []}, caps, 0, set())
    assert any(c[1] == "search_documents" for c in client.calls)
    assert len(res["findings"]) == 1
