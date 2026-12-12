from __future__ import annotations

import pytest

from agent.agents.critic_agent import validate_report_completeness
from agent.agents.planner_agent import run_planner_agent
from agent.synthesizer import synthesize


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query,expected_type,expected_section_kw",
    [
        ("Compare AI/ML and Deep Learning with examples.", "Educational / Concept Explanation", "Examples"),
        ("Explain AIML and DL.", "Educational / Concept Explanation", "Definitions"),
        ("Design a production-ready Agentic RAG system for enterprise documents.", "Technical Architecture / System Design", "Architecture"),
        ("Compare LangGraph, CrewAI and AutoGen.", "Framework / Library Comparison", "Comparison"),
        ("Analyze the architecture and security of a GitHub repository.", "GitHub Repository Analysis", "Repository"),
        ("Why does my FastAPI application return connection refused?", "Troubleshooting / Problem Solving", "Root-Cause"),
        ("Explain the latest developments in multimodal AI.", "Current Technology / Industry Research", "Recent"),
    ],
)
async def test_dynamic_question_classification_7_categories(monkeypatch, query, expected_type, expected_section_kw):
    async def fake_json(self, system, user):
        return None  # Exercise deterministic classification fallback

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    caps = {"web": {"status": "connected"}, "github": {"status": "connected"}, "knowledge": {"status": "connected"}}
    plan = await run_planner_agent(query, caps)
    assert plan.question_type == expected_type
    assert any(expected_section_kw.lower() in s.lower() for s in plan.required_sections)


@pytest.mark.asyncio
async def test_aiml_acronym_ambiguity_handled(monkeypatch):
    async def fake_json(self, system, user):
        return None

    monkeypatch.setattr("agent.ollama.GroqClient.json", fake_json)
    plan = await run_planner_agent("Explain AIML and DL.", {"web": {"status": "connected"}})
    assert "Artificial Intelligence Markup Language" in plan.ambiguity_note
    assert "AI/ML" in plan.ambiguity_note


@pytest.mark.asyncio
async def test_synthesizer_uses_dynamic_sections_without_rag_pollution(monkeypatch):
    captured = {}

    async def fake_text(self, system, user):
        captured["system"] = system
        return "Educational Report " * 50

    monkeypatch.setattr("agent.ollama.GroqClient.text", fake_text)
    plan = {
        "objective": "Compare AI/ML and Deep Learning with examples.",
        "question_type": "Educational / Concept Explanation",
        "required_sections": ["Introduction", "Definitions", "Examples", "Conclusion"],
        "entities": ["AI/ML", "Deep Learning"],
    }
    ev = [{"server": "web", "tool": "search_web", "output_summary": "https://example.com/ml-vs-dl"}]
    report = await synthesize(plan, ev, [])
    assert "Educational Report" in report
    assert "Examples" in captured["system"]
    assert "Do NOT add unrelated topics" in captured["system"]


def test_critic_validates_dynamic_required_sections():
    missing = validate_report_completeness(
        "Introduction\n" + ("A" * 450) + "\nSources\nhttps://example.com",
        required_sections=["Introduction", "Definitions", "Examples"],
    )
    assert any("Definitions" in m for m in missing)
    assert any("Examples" in m for m in missing)
