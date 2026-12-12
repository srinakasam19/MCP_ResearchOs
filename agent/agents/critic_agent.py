from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field

from agent.ollama import GroqClient


class ClaimVerification(BaseModel):
    framework: str
    feature: str
    claim: str
    evidence_url: str = ""
    evidence_type: str = "official"
    verification_status: str = "unverified"
    last_verified_date: str = Field(default_factory=lambda: datetime.now(timezone.utc).date().isoformat())


def verify_report_claims(report_text: str, evidence: list[dict[str, Any]]) -> list[ClaimVerification]:
    """Check generated report text against evidence for known factual contradictions."""
    issues: list[ClaimVerification] = []
    rl = report_text.lower()
    ev_text = " ".join(e.get("output_summary", "").lower() for e in evidence)

    if ('"archived": true' in ev_text or "archived: true" in ev_text) and (
        "actively maintained" in rl or "recommended for new production" in rl
    ):
        issues.append(
            ClaimVerification(
                framework="AutoGen",
                feature="maintenance_status",
                claim="Described as actively maintained or recommended for new production despite archived repo status.",
                evidence_url="https://github.com/microsoft/autogen",
                verification_status="contradicted",
            )
        )

    if "openai agents sdk" in rl and ("agentcontext" in rl or "userproxy" in rl):
        issues.append(
            ClaimVerification(
                framework="OpenAI Agents SDK",
                feature="api_terminology",
                claim="Uses incorrect AgentContext or UserProxy terminology.",
                evidence_url="https://openai.github.io/openai-agents-python/",
                verification_status="contradicted",
            )
        )

    if "langgraph" in rl and ("dag-only" in rl or "only supports dag" in rl):
        issues.append(
            ClaimVerification(
                framework="LangGraph",
                feature="orchestration",
                claim="Incorrectly described as DAG-only; LangGraph supports cyclic stateful graphs.",
                evidence_url="https://langchain-ai.github.io/langgraph/",
                verification_status="contradicted",
            )
        )

    if "crewai" in rl and "redis" in rl and "redis" not in ev_text:
        issues.append(
            ClaimVerification(
                framework="CrewAI",
                feature="persistence",
                claim="Claims Redis as default storage without supporting evidence.",
                evidence_url="https://docs.crewai.com/",
                verification_status="unsupported",
            )
        )

    return issues


def validate_report_completeness(
    report: str,
    question_type: str = "general",
    required_sections: list[str] | None = None,
    research_objectives: list[str] | None = None,
) -> list[str]:
    """Detect missing major sections, unmet objectives, or truncated synthesis."""
    missing: list[str] = []
    rl = report.lower()
    if len(report.strip()) < 400:
        missing.append("Report is too short / truncated (< 400 chars).")
    if "executive summary" not in rl and "summary" not in rl and "introduction" not in rl:
        missing.append("Missing Executive Summary / Introduction section.")
    if "sources" not in rl and "references" not in rl:
        missing.append("Missing Sources / Verified References section.")
    if required_sections:
        for sec in required_sections:
            key = sec.lower().split()[0]
            if key not in rl:
                missing.append(f"Missing required section: {sec}")
    elif question_type == "architecture":
        for sec in ("ingestion", "hybrid", "multi-agent", "trade-off", "failure"):
            if sec not in rl:
                missing.append(f"Missing architecture topic: {sec}")
    return missing


class CriticVerification(BaseModel):
    sufficient: bool
    needs_more_research: bool
    missing_evidence: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    rationale: str = ""


async def run_critic_agent(
    plan: dict[str, Any],
    evidence: list[dict[str, Any]],
    iteration: int,
    max_iterations: int = 2,
) -> CriticVerification:
    """Inspect merged findings, detect gaps/contradictions, and decide on retry."""
    if not evidence:
        can_retry = iteration < max_iterations
        return CriticVerification(
            sufficient=False,
            needs_more_research=can_retry,
            missing_evidence=["No evidence collected from any MCP server."],
            rationale="Evidence list is empty.",
        )

    # Bounded retry check: never request more research if max_iterations reached
    if iteration >= max_iterations:
        return CriticVerification(
            sufficient=True,
            needs_more_research=False,
            rationale=f"Reached maximum research iterations ({max_iterations}).",
        )

    evidence_preview = "\n".join(
        f"- [{e.get('server')}.{e.get('tool')}] {e.get('output_summary', '')[:300]}"
        for e in evidence[:8]
    )

    llm_result = await GroqClient().json(
        "You are a research critic. Inspect the collected evidence against the objective.\n"
        "Return ONLY JSON:\n"
        "{\n"
        '  "sufficient": true/false,\n'
        '  "needs_more_research": true/false,\n'
        '  "missing_evidence": ["..."],\n'
        '  "contradictions": ["..."],\n'
        '  "unsupported_claims": ["..."],\n'
        '  "rationale": "..."\n'
        "}",
        f"Objective: {plan.get('objective', '')}\nIteration: {iteration}\nEvidence:\n{evidence_preview}",
    )

    if isinstance(llm_result, dict) and "sufficient" in llm_result:
        sufficient = bool(llm_result.get("sufficient", True))
        needs_more = bool(llm_result.get("needs_more_research", not sufficient)) and iteration < max_iterations
        return CriticVerification(
            sufficient=sufficient,
            needs_more_research=needs_more,
            missing_evidence=[str(x) for x in llm_result.get("missing_evidence", [])],
            contradictions=[str(x) for x in llm_result.get("contradictions", [])],
            unsupported_claims=[str(x) for x in llm_result.get("unsupported_claims", [])],
            rationale=str(llm_result.get("rationale", "")),
        )

    # Deterministic fallback when LLM is unavailable: verify entity coverage, source URLs, and archived status
    entities = [str(e).strip() for e in plan.get("entities", []) if str(e).strip()]
    missing_entities = [
        ent for ent in entities
        if not any(ent.lower() in (e.get("output_summary", "") + str(e.get("arguments", ""))).lower() for e in evidence)
    ]
    has_urls = any("http://" in e.get("output_summary", "") or "https://" in e.get("output_summary", "") for e in evidence)
    archived_flags = [
        e.get("output_summary", "")[:120]
        for e in evidence
        if '"archived": true' in e.get("output_summary", "").lower() or "archived: true" in e.get("output_summary", "").lower()
    ]

    missing_msgs = [f"No supporting evidence found for entity: {ent}" for ent in missing_entities]
    if len(evidence) < 2:
        missing_msgs.append("Fewer than 2 evidence items collected.")
    if not has_urls:
        missing_msgs.append("No source URLs found in collected evidence.")

    enough = len(evidence) >= 2 and not missing_entities and has_urls
    return CriticVerification(
        sufficient=enough,
        needs_more_research=(not enough) and (iteration < max_iterations),
        missing_evidence=missing_msgs,
        contradictions=[f"Archived repository detected: {a}" for a in archived_flags],
        unsupported_claims=missing_msgs,
        rationale="Deterministic entity-coverage, URL provenance, and maintenance-status verification.",
    )
