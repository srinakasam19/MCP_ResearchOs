from __future__ import annotations

import io
import pytest
from pypdf import PdfReader

from agent.agents.critic_agent import verify_report_claims
from agent.synthesizer import synthesize
from backend.pdf_export import _clean_text, generate_research_pdf


def test_archived_autogen_flagged_when_claimed_active():
    ev = [{"output_summary": '{"full_name": "microsoft/autogen", "archived": true}'}]
    issues = verify_report_claims("AutoGen is actively maintained and recommended for new production.", ev)
    assert any(i.framework == "AutoGen" and i.verification_status == "contradicted" for i in issues)


def test_incorrect_openai_sdk_api_names_flagged():
    issues = verify_report_claims("OpenAI Agents SDK uses AgentContext and UserProxy.", [])
    assert any(i.framework == "OpenAI Agents SDK" and i.verification_status == "contradicted" for i in issues)


def test_langgraph_dag_only_claim_flagged():
    issues = verify_report_claims("LangGraph is a DAG-only framework.", [])
    assert any(i.framework == "LangGraph" and i.verification_status == "contradicted" for i in issues)


@pytest.mark.asyncio
async def test_synthesizer_includes_crewai_mcps_and_langgraph_persistence_rules(monkeypatch):
    captured = {}

    async def fake_text(self, system, user):
        captured["system"] = system
        return "Report " * 30

    monkeypatch.setattr("agent.ollama.GroqClient.text", fake_text)
    await synthesize({"objective": "Compare LangGraph and CrewAI", "entities": ["LangGraph", "CrewAI"]}, [{"server": "web", "tool": "search_web", "output_summary": "https://docs.crewai.com/"}], [])
    assert "`mcps`" in captured["system"]
    assert "checkpointer persistence" in captured["system"]
    assert "Microsoft Agent Framework" in captured["system"]


def test_pdf_unicode_and_table_rendering():
    cleaned = _clean_text("multi\u2011agent\u2013test \u2192 ok\u2026")
    assert "?" not in cleaned
    assert cleaned == "multi-agent-test -> ok..."

    session = {
        "id": "tbl-1",
        "topic": "Table Test",
        "timestamp": "2026-12-12T12:00:00Z",
        "state": {
            "report": "Comparison\n\n| Framework | MCP |\n|---|---|\n| LangGraph | Official integration |",
            "evidence": [],
        },
    }
    pdf_bytes = generate_research_pdf(session)
    assert pdf_bytes.startswith(b"%PDF-")
    text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf_bytes)).pages)
    assert "LangGraph" in text
