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
