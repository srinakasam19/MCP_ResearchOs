from __future__ import annotations
from .ollama import GroqClient

# Max chars per evidence item sent to the LLM
_EVIDENCE_TRIM = 900
# Max total evidence chars sent in the user message
_TOTAL_EVIDENCE_TRIM = 10000


def _trim_evidence(evidence: list[dict]) -> list[dict]:
    """Return a copy of evidence with output_summary trimmed to avoid 413 errors."""
    out = []
    budget = _TOTAL_EVIDENCE_TRIM
    for e in evidence:
        summary = e.get("output_summary", "")[:_EVIDENCE_TRIM]
        budget -= len(summary)
        out.append({**e, "output_summary": summary})
        if budget <= 0:
            break
    return out


def _detect_question_type(objective: str, entities: list[str]) -> str:
    """Detect the type of question to adapt the report format."""
    obj_lower = objective.lower()
    if any(w in obj_lower for w in ["design", "architecture", "production-ready", "reference architecture"]):
        return "architecture"
    if any(w in obj_lower for w in ["compare", "vs", "versus", "difference", "better"]):
        return "comparison"
    if any(w in obj_lower for w in ["how to", "how do", "tutorial", "guide", "setup", "install"]):
        return "howto"
    if any(w in obj_lower for w in ["what is", "what are", "explain", "describe", "overview"]):
        return "explainer"
    if any(w in obj_lower for w in ["best", "top", "recommend", "suggest", "which"]):
        return "recommendation"
    if len(entities) >= 2:
        return "comparison"
    return "general"


def _build_fallback(objective: str, evidence: list[dict], entities: list[str]) -> str:
    """Build a deterministic plain-text report from collected evidence."""
    title = objective[:44]
    border     = "\u2554" + "\u2550" * 46 + "\u2557"
    title_row  = "\u2551 " + title.ljust(44) + " \u2551"
    border_bot = "\u255a" + "\u2550" * 46 + "\u255d"

    # Build per-entity sections from evidence
    entity_sections = []
    for ent in entities:
        related = [
            e.get("output_summary", "")
            for e in evidence
            if ent.lower() in str(e.get("arguments", "")).lower()
            or ent.lower() in e.get("output_summary", "").lower()
        ]
        if related:
            snippet = related[0][:400].strip()
            if snippet:
                entity_sections.append(f"{ent}\n{'\u2500' * len(ent)}\n{snippet}")
            else:
                entity_sections.append(f"{ent}\n{'\u2500' * len(ent)}\nNo detailed information collected for {ent}.")
        else:
            entity_sections.append(f"{ent}\n{'\u2500' * len(ent)}\nNo detailed information collected for {ent}.")

    # If no entities, show raw evidence summaries
    if not entity_sections:
        for e in evidence[:4]:
            src = f"{e.get('server', '')}.{e.get('tool', '')}"
            snippet = e.get("output_summary", "")[:400].strip()
            if snippet:
                entity_sections.append(f"Source: {src}\n{'\u2500' * 20}\n{snippet}")

    sources = list({e.get("server", "") + "." + e.get("tool", "") for e in evidence})[:8]
    source_lines = [f"\u2022 {s}" for s in sources if s.strip(".")]

    lines = [
        border, title_row, border_bot, "",
        "Summary",
        "\u2500" * 18,
        "",
        f"Research findings on: {', '.join(entities) if entities else objective[:80]}",
        "",
    ]

    for section in entity_sections:
        lines.append(section)
        lines.append("")

    lines.extend([
        "",
        "SOURCES",
        "\u2500" * 45,
        "",
    ])
    lines.extend(source_lines if source_lines else [
        "\u2022 Web search results",
        "\u2022 GitHub repositories",
    ])

    return "\n".join(lines)


async def synthesize(plan: dict, evidence: list[dict], errors: list[str] | None = None) -> str:
    objective = plan.get("objective", "Research Report")
    entities = plan.get("entities", [])
    entities = [str(e) if not isinstance(e, str) else e for e in entities if e]
    errors = errors or []

    requires_research = plan.get("requires_research", True)
    if not requires_research:
        prompt = f"""You are an intelligent assistant. Write a clear, factual answer to the user's question.

RULES:
- PLAIN TEXT ONLY. No markdown (no **, ##, |pipes|, backticks).
- Use Unicode box-drawing for borders: \u2554 \u2551 \u255a \u2550 \u2500
- Answer directly from your own knowledge.

FORMAT:

\u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2557
\u2551 [TITLE IN UPPERCASE, MAX 44 CHARS]          \u2551
\u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d

Executive Summary
{'\u2500' * 18}

[Direct factual answer to the question based on your own knowledge]

SOURCES
{'\u2500' * 45}

\u2022 Direct LLM Knowledge
"""
        generated = await GroqClient().text(prompt, f"User's question: {objective}")
        return generated if generated else "Could not generate answer."

    if not evidence:
        failure_lines = [
            "# Research could not be completed",
            "",
            f"**Topic:** {objective}",
            "",
            "No source evidence was collected, so no comparison or recommendation is available. Possible causes:",
            "",
            "1. MCP servers are not running. Start with: python run_all.py",
            "2. Web search returned no results. Check internet access.",
            "3. The query may need rephrasing for better results.",
        ]
        if errors:
            failure_lines.extend(["", "## Errors encountered", ""])
            failure_lines.extend(f"- `{e}`" for e in errors[:8])
        return "\n".join(failure_lines)

    question_type = _detect_question_type(objective, entities)
    plan_qtype = plan.get("question_type", "")
    required_sections = plan.get("required_sections") or []
    ambiguity_note = plan.get("ambiguity_note", "")
    fallback = _build_fallback(objective.upper(), evidence, entities)

    trimmed = _trim_evidence(evidence)
    evidence_text = "\n\n".join(
        f"[{e['server']}.{e['tool']}]\n{e.get('output_summary', '')}"
        for e in trimmed
    )

    entity_list = ", ".join(entities) if entities else "the topics in the question"

    # Build format instructions dynamically from plan.required_sections if provided
    if required_sections:
        sec_blocks = "\n\n".join(
            f"{sec}\n{'\u2500' * 45}\n[Address '{sec}' thoroughly based ONLY on the evidence. Include source URLs where applicable.]"
            for sec in required_sections
        )
        ambiguity_rule = f"\n- AMBIGUITY NOTE: Explicitly address this at the top: {ambiguity_note}" if ambiguity_note else ""
        format_body = f"{sec_blocks}\n"
    elif question_type == "comparison":
        format_body = f"""
Detailed Findings
{'\u2500' * 18}

[For each of {entity_list}, write 3-4 concise sentences covering:
what it is, key features, and best use cases. Base this ONLY on the evidence.]


COMPARISON
{'\u2500' * 45}

[Create an evidence-backed per-framework feature matrix covering:
orchestration, MCP (Model Context Protocol), RAG, memory, persistence, HITL, observability, evaluation, scalability.
Classify each cell ONLY as: Native, Official integration, Third-party integration, Custom implementation, Not documented, or Not verified.
Framework-specific accuracy rules:
- AutoGen: If official repo evidence shows archived status, state it is archived, do NOT describe it as actively maintained or recommend it for new production, and mention Microsoft Agent Framework as Microsoft's recommended successor.
- OpenAI Agents SDK: Verify MCP, sessions, HITL, tracing, and evaluation from official docs; NEVER invent AgentContext or UserProxy.
- CrewAI: Verify MCP via documented `mcps` capability, memory, knowledge, flows, persistence, and HITL; do NOT claim Redis is a default backend unless confirmed in evidence.
- LangGraph: Do NOT describe as DAG-only (it supports cyclic stateful graphs); distinguish graph state, checkpointer persistence, long-term memory, LangSmith observability, and separate MCP integration.
Preserve exact retrieved repository metrics (stars, forks, dates) without rounding or altering.
Include official documentation and repository URLs (label Official vs Secondary sources).
Include a "LIMITATIONS & UNVERIFIED CLAIMS" section.
If recommending a hybrid architecture, explain both the benefit and operational trade-offs.]


RECOMMENDATION
{'\u2500' * 45}

[For each of {entity_list}, write 1-2 sentences on when to choose it.]
"""
    elif question_type == "howto":
        format_body = f"""
Overview
{'\u2500' * 18}

[Brief explanation of what {entity_list} is and why it matters.]


Steps / Guide
{'\u2500' * 45}

[Based on the evidence, list the key steps or instructions.
Number each step. Be practical and specific.]


Tips and Resources
{'\u2500' * 45}

[Any important tips, common pitfalls, or useful links found in the evidence.]
"""
    elif question_type == "recommendation":
        format_body = f"""
Options Overview
{'\u2500' * 18}

[Briefly describe each option found in the evidence.]


Analysis
{'\u2500' * 45}

[Compare the options based on evidence. Mention pros and cons.]


Recommendation
{'\u2500' * 45}

[Clear recommendation with reasoning based on the evidence.]
"""
    elif question_type == "architecture":
        format_body = f"""
Architecture and Component Choices
{'\u2500' * 45}
[Summarize core architecture and component choices grounded in evidence.]

Document Ingestion, Chunking, Embeddings & Retrieval
{'\u2500' * 45}
[Cover ingestion, chunking, embedding/retrieval comparison, hybrid search, reranking, and query rewriting.]

Multi-Agent, MCP & Hallucination Prevention
{'\u2500' * 45}
[Cover multi-agent orchestration, MCP integration, hallucination prevention, source attribution, evaluation strategy, and human approval workflows.]

Trade-offs, Failure Modes & Scalable Reference Architecture
{'\u2500' * 45}
[Cover technology trade-offs, failure modes and mitigations, and scalable reference architecture.]

Verified References & Limitations
{'\u2500' * 45}
[List clickable source URLs from evidence and explicitly note any unverified areas.]
"""
    elif question_type == "architecture":
        format_body = f"""
Architecture and Component Choices
{'\u2500' * 45}
[Summarize core architecture and component choices grounded in evidence.]

Document Ingestion, Chunking, Embeddings & Retrieval
{'\u2500' * 45}
[Cover ingestion, chunking, embedding/retrieval comparison, hybrid search, reranking, and query rewriting.]

Multi-Agent, MCP & Hallucination Prevention
{'\u2500' * 45}
[Cover multi-agent orchestration, MCP integration, hallucination prevention, source attribution, evaluation strategy, and human approval workflows.]

Trade-offs, Failure Modes & Scalable Reference Architecture
{'\u2500' * 45}
[Cover technology trade-offs, failure modes and mitigations, and scalable reference architecture.]

Verified References & Limitations
{'\u2500' * 45}
[List clickable source URLs from evidence and explicitly note any unverified areas.]
"""
    else:
        # General / explainer
        format_body = f"""
Key Findings
{'\u2500' * 18}

[Summarize the main findings from the evidence in 3-5 clear paragraphs.
Cover: what it is, how it works, key features, and practical applications.
Only state facts supported by the evidence.]


{"Details on " + entity_list if entities else "Additional Details"}
{'\u2500' * 45}

[Any additional details, statistics, or context from the evidence.]
"""

    prompt = f"""You are a research analyst. Write a clear, evidence-based report answering the user's question.

RULES:
- PLAIN TEXT ONLY. No markdown (no **, ##, |pipes|, backticks).
- Use Unicode box-drawing for borders: \u2554 \u2551 \u255a \u2550 \u2500
- Base ALL facts on the provided evidence. Do NOT make up information.
- Focus on answering the user's actual question: {objective}
- Question Category: {plan_qtype or question_type}
- Only discuss: {entity_list}. Do NOT add unrelated topics (such as MCP, RAG, HITL, or orchestration unless the question asks about them).{ambiguity_rule if required_sections else ""}

FORMAT:

\u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2557
\u2551 [TITLE IN UPPERCASE, MAX 44 CHARS]          \u2551
\u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d

Executive Summary
{'\u2500' * 18}

[3 concise sentences directly answering the user's question.]

{format_body}

SOURCES
{'\u2500' * 45}

[List each source as: \u2022 server.tool]
"""

    user_msg = f"User's question: {objective}\n\nEvidence collected:\n{evidence_text}"

    generated = await GroqClient().text(prompt, user_msg)
    return generated if generated and len(generated) > 600 else fallback
