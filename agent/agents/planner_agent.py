from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

from agent.ollama import GroqClient
from agent.planner import create_plan

QuestionCategory = Literal[
    "Educational / Concept Explanation",
    "Technology Comparison",
    "Technical Architecture / System Design",
    "Framework / Library Comparison",
    "Implementation / Coding Research",
    "GitHub Repository Analysis",
    "Troubleshooting / Problem Solving",
    "Current Technology / Industry Research",
    "General Research",
]


class QuestionClassification(BaseModel):
    question_type: QuestionCategory = "General Research"
    user_intent: str = ""
    research_objectives: list[str] = Field(default_factory=list)
    required_sections: list[str] = Field(default_factory=list)
    recommended_agents: list[str] = Field(default_factory=lambda: ["web"])
    recommended_mcp_tools: list[str] = Field(default_factory=lambda: ["search_web"])
    verification_requirements: list[str] = Field(default_factory=list)
    expected_output_format: str = "structured_narrative"
    ambiguity_note: str = ""


class ExecutionPlan(BaseModel):
    objective: str
    question_type: QuestionCategory = "General Research"
    user_intent: str = ""
    research_objectives: list[str] = Field(default_factory=list)
    required_sections: list[str] = Field(default_factory=list)
    verification_requirements: list[str] = Field(default_factory=list)
    expected_output_format: str = "structured_narrative"
    ambiguity_note: str = ""
    questions: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    methodology: str = ""
    requires_research: bool = True
    required_agents: list[str] = Field(default_factory=lambda: ["web", "github", "knowledge"])
    dependencies: dict[str, list[str]] = Field(
        default_factory=lambda: {
            "web": [],
            "github": [],
            "knowledge": [],
            "critic": ["web", "github", "knowledge"],
            "synthesizer": ["critic"],
        }
    )


def _fallback_classification(request: str, available_servers: list[str]) -> QuestionClassification:
    rl = request.lower()
    ambiguity = ""
    if "aiml" in rl and "ai/ml" not in rl:
        ambiguity = "Note: 'AIML' can refer to Artificial Intelligence Markup Language or AI/ML (Artificial Intelligence / Machine Learning). Both interpretations are addressed."

    if any(w in rl for w in ["github", "repository", "repo "]):
        qtype: QuestionCategory = "GitHub Repository Analysis"
        sections = ["Repository Overview", "Technology Stack", "Code Structure", "Implementation Analysis", "Risks and Recommendations"]
        agents = [a for a in ("github", "web") if a in available_servers] or available_servers
        fmt = "technical_analysis"
    elif any(w in rl for w in ["why does", "error", "connection refused", "troubleshoot", "fix", "debug"]):
        qtype = "Troubleshooting / Problem Solving"
        sections = ["Problem Description", "Root-Cause Analysis", "Evidence", "Resolution Steps", "Verification"]
        agents = [a for a in ("web", "knowledge") if a in available_servers] or available_servers
        fmt = "diagnostic_guide"
    elif any(w in rl for w in ["design", "architecture", "system design", "reference architecture"]):
        qtype = "Technical Architecture / System Design"
        sections = ["Executive Summary", "Architecture and Components", "Technology Choices", "Trade-offs", "Failure Modes", "Scalable Reference Architecture"]
        agents = available_servers
        fmt = "architecture_blueprint"
    elif any(w in rl for w in ["langgraph", "crewai", "autogen", "sdk", "framework", "library"]) and any(w in rl for w in ["compare", "vs", "versus"]):
        qtype = "Framework / Library Comparison"
        sections = ["Overview", "Comparison Criteria", "Comparison Table", "Advantages and Disadvantages", "Recommendation"]
        agents = [a for a in ("web", "github") if a in available_servers] or available_servers
        fmt = "comparison_matrix"
    elif any(w in rl for w in ["compare", "vs", "versus", "difference"]) and not any(w in rl for w in ["explain", "what is", "with examples"]):
        qtype = "Technology Comparison"
        sections = ["Overview", "Comparison Criteria", "Comparison Table", "Advantages and Disadvantages", "Practical Use Cases", "Recommendation"]
        agents = [a for a in ("web", "github") if a in available_servers] or available_servers
        fmt = "comparison_matrix"
    elif any(w in rl for w in ["latest", "recent", "2025", "2026", "trends", "developments"]):
        qtype = "Current Technology / Industry Research"
        sections = ["Executive Summary", "Recent Developments", "Key Sources and Dates", "Limitations"]
        agents = [a for a in ("web",) if a in available_servers] or available_servers
        fmt = "industry_brief"
    elif any(w in rl for w in ["explain", "what is", "with examples", "concept", "ai/ml", "deep learning", "aiml"]):
        qtype = "Educational / Concept Explanation"
        sections = ["Introduction", "Definitions", "Explanation", "Examples", "Key Differences", "Applications", "Conclusion"]
        agents = [a for a in ("web", "knowledge") if a in available_servers] or available_servers
        fmt = "educational_narrative"
    else:
        qtype = "General Research"
        sections = ["Executive Summary", "Key Findings", "Sources and Limitations"]
        agents = available_servers
        fmt = "structured_narrative"

    return QuestionClassification(
        question_type=qtype,
        user_intent=request,
        research_objectives=[request],
        required_sections=sections,
        recommended_agents=agents,
        recommended_mcp_tools=["search_web"] if "web" in agents else [],
        verification_requirements=["Verify claims against retrieved sources", "Preserve source URLs"],
        expected_output_format=fmt,
        ambiguity_note=ambiguity,
    )


async def run_planner_agent(request: str, capabilities: dict[str, Any] | None = None) -> ExecutionPlan:
    """Classify the user question dynamically and build an adaptive ExecutionPlan."""
    normalized_request = request
    if "mcp" in request.lower() and "model context protocol" not in request.lower():
        normalized_request = f"{request} (Note: MCP = Model Context Protocol)"
    base_plan = await create_plan(normalized_request)
    requires_research = bool(base_plan.get("requires_research", True))

    available_servers = [
        name
        for name in ("web", "github", "knowledge")
        if not capabilities or capabilities.get(name, {}).get("status") == "connected"
    ]
    if not available_servers:
        available_servers = ["web", "github", "knowledge"]

    fallback_cls = _fallback_classification(request, available_servers)

    cls_result = await GroqClient().json(
        "You are a research question classifier and planner.\n"
        "Classify the user's question into ONE of:\n"
        "Educational / Concept Explanation, Technology Comparison, Technical Architecture / System Design, "
        "Framework / Library Comparison, Implementation / Coding Research, GitHub Repository Analysis, "
        "Troubleshooting / Problem Solving, Current Technology / Industry Research, General Research.\n"
        "Return ONLY JSON with fields:\n"
        "question_type, user_intent, research_objectives (list), required_sections (list), "
        "recommended_agents (subset of available), recommended_mcp_tools (list), "
        "verification_requirements (list), expected_output_format (string), ambiguity_note (string, if acronyms are ambiguous).\n"
        "Do NOT inject RAG/MCP/HITL sections into ordinary educational or troubleshooting questions.",
        f"Question: {request}\nAvailable agents: {available_servers}",
    )

    if isinstance(cls_result, dict) and cls_result.get("question_type"):
        try:
            cls = QuestionClassification(**{**fallback_cls.model_dump(), **cls_result})
        except Exception:
            cls = fallback_cls
    else:
        cls = fallback_cls

    if not requires_research:
        return ExecutionPlan(
            objective=base_plan.get("objective", request),
            question_type=cls.question_type,
            user_intent=cls.user_intent,
            research_objectives=cls.research_objectives,
            required_sections=cls.required_sections,
            verification_requirements=cls.verification_requirements,
            expected_output_format=cls.expected_output_format,
            ambiguity_note=cls.ambiguity_note,
            questions=base_plan.get("questions", []),
            entities=base_plan.get("entities", []),
            methodology=base_plan.get("methodology", "Direct answer"),
            requires_research=False,
            required_agents=[],
            dependencies={"synthesizer": []},
        )

    required_agents = [a for a in cls.recommended_agents if a in available_servers] or available_servers

    return ExecutionPlan(
        objective=base_plan.get("objective", request),
        question_type=cls.question_type,
        user_intent=cls.user_intent,
        research_objectives=cls.research_objectives,
        required_sections=cls.required_sections,
        verification_requirements=cls.verification_requirements,
        expected_output_format=cls.expected_output_format,
        ambiguity_note=cls.ambiguity_note,
        questions=base_plan.get("questions", []),
        entities=base_plan.get("entities", []),
        methodology=base_plan.get("methodology", ""),
        requires_research=True,
        required_agents=required_agents,
        dependencies={
            **{a: [] for a in required_agents},
            "critic": list(required_agents),
            "synthesizer": ["critic"],
        },
    )
