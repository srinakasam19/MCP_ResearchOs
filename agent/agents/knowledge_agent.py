from __future__ import annotations

import json
from typing import Any

from agent.ollama import GroqClient
from .base import execute_mcp_actions, make_call_key, server_is_connected


def _parse_semantic_chunks(finding: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract structured chunk dicts from a semantic_search MCP finding."""
    raw = finding.get("output_summary", "")
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [x for x in parsed if isinstance(x, dict)]
        if isinstance(parsed, dict) and "chunk_id" in parsed:
            return [parsed]
    except Exception:
        pass
    return []


def _format_grounded_finding(chunk: dict[str, Any], query: str) -> dict[str, Any]:
    filename = chunk.get("filename", "unknown")
    page = chunk.get("page")
    chunk_id = chunk.get("chunk_id", "")
    score = chunk.get("score", 0.0)
    text = chunk.get("text", "")
    page_str = f"p.{page}" if page is not None else "n/a"
    citation = f"[{filename} | {page_str} | {chunk_id} | score={score}]"
    return {
        "agent": "knowledge_agent",
        "server": "knowledge",
        "tool": "semantic_search",
        "arguments": {"query": query},
        "output_summary": f"{citation}\n{text}",
        "source": f"MCP:knowledge.semantic_search ({filename})",
        "metadata": {
            "filename": filename,
            "page": page,
            "chunk_id": chunk_id,
            "score": score,
            "document_id": chunk.get("document_id"),
        },
    }


async def _plan_retrieval(objective: str, entities: list[str]) -> tuple[bool, str]:
    default_query = f"{objective[:80]} {' '.join(entities[:3])}".strip()
    res = await GroqClient().json(
        "You are a knowledge retrieval planner. Decide if internal documents may be relevant "
        "and generate a concise semantic search query.\n"
        'Return ONLY JSON: {"relevant": true/false, "query": "..."}',
        f"Objective: {objective}\nEntities: {entities}",
    )
    if isinstance(res, dict):
        relevant = bool(res.get("relevant", True))
        query = str(res.get("query") or default_query).strip() or default_query
        return relevant, query
    return True, default_query


async def _rewrite_query(objective: str, previous_query: str) -> str:
    res = await GroqClient().json(
        "Rewrite the search query to improve semantic retrieval from internal documents.\n"
        'Return ONLY JSON: {"query": "..."}',
        f"Objective: {objective}\nPrevious query: {previous_query}",
    )
    if isinstance(res, dict) and res.get("query"):
        return str(res["query"]).strip()
    return f"{objective[:60]} overview details".strip()


async def run_knowledge_agent(
    client: Any,
    plan: dict[str, Any],
    capabilities: dict[str, Any],
    iteration: int,
    seen_calls: set[str],
) -> dict[str, Any]:
    """Agentic RAG Knowledge Agent using semantic_search with bounded query-rewrite retry."""
    if not server_is_connected(capabilities, "knowledge"):
        return {
            "findings": [],
            "errors": ["knowledge_agent: Knowledge MCP server is unavailable"],
            "actions": [],
        }

    objective = plan.get("objective", "")
    entities = [str(e).strip() for e in plan.get("entities", []) if str(e).strip()]

    relevant, query = await _plan_retrieval(objective, entities)
    if not relevant:
        return {"findings": [], "errors": [], "actions": []}

    all_findings: list[dict[str, Any]] = []
    all_errors: list[str] = []
    all_actions: list[dict[str, Any]] = []

    async def _run_semantic(q: str) -> tuple[list[dict[str, Any]], list[str]]:
        action = {"server": "knowledge", "tool": "semantic_search", "arguments": {"query": q, "top_k": 5}}
        raw_findings, errs, executed = await execute_mcp_actions(client, [action], seen_calls, "knowledge_agent")
        all_actions.extend(executed)
        all_errors.extend(errs)
        grounded: list[dict[str, Any]] = []
        for f in raw_findings:
            chunks = _parse_semantic_chunks(f)
            if chunks:
                grounded.extend(_format_grounded_finding(c, q) for c in chunks)
            elif f.get("output_summary", "").strip() not in ("", "[]"):
                grounded.append(f)
        return grounded, errs

    findings, errs = await _run_semantic(query)

    # Fallback to keyword search_documents if semantic_search errored
    if errs and not findings:
        fb_action = {"server": "knowledge", "tool": "search_documents", "arguments": {"query": query, "limit": 5}}
        fb_findings, fb_errs, fb_exec = await execute_mcp_actions(client, [fb_action], seen_calls, "knowledge_agent")
        all_actions.extend(fb_exec)
        all_errors.extend(fb_errs)
        all_findings.extend(fb_findings)
        return {"findings": all_findings, "errors": all_errors, "actions": all_actions}

    # Filter out low-relevance chunks so unrelated internal docs don't pollute external comparisons
    MIN_RELEVANCE_SCORE = 0.42
    relevant_findings = [
        f for f in findings
        if ("metadata" not in f) or (f.get("metadata", {}).get("score", 0.0) >= MIN_RELEVANCE_SCORE)
    ]
    if relevant_findings:
        findings = relevant_findings
    elif not errs:
        # Evaluate relevance; rewrite and retry once if empty or below threshold
        rewritten = await _rewrite_query(objective, query)
        if make_call_key("knowledge", "semantic_search", {"query": rewritten, "top_k": 5}) not in seen_calls:
            retry_findings, _ = await _run_semantic(rewritten)
            findings = [
                f for f in retry_findings
                if f.get("metadata", {}).get("score", 0.0) >= MIN_RELEVANCE_SCORE
            ]
        else:
            findings = []

    all_findings.extend(findings)
    return {"findings": all_findings, "errors": all_errors, "actions": all_actions}
