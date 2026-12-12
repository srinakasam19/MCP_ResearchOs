import pytest

from agent.synthesizer import synthesize


@pytest.mark.asyncio
async def test_empty_evidence_never_produces_recommendation():
    report = await synthesize(
        {"objective": "Compare agent frameworks"},
        [],
        ["web.search_web: Connection timeout"],
    )

    assert "No source evidence was collected" in report
    assert "no comparison or recommendation is available" in report
    assert "Connection timeout" in report


def test_architecture_question_type_and_completeness_check():
    from agent.synthesizer import _detect_question_type
    from agent.agents.critic_agent import validate_report_completeness

    qtype = _detect_question_type("Design a production-ready Agentic RAG system", [])
    assert qtype == "architecture"

    short_missing = validate_report_completeness("Executive Summary\nToo short.", question_type="architecture")
    assert any("truncated" in m for m in short_missing)
    assert any("Sources" in m for m in short_missing)
    assert any("ingestion" in m for m in short_missing)
