from __future__ import annotations

from typing import Any, TypedDict


class ResearchState(TypedDict, total=False):
    # Existing fields (preserved for backend/frontend compatibility)
    request: str
    capabilities: dict[str, Any]
    plan: dict[str, Any]
    actions: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    report: str
    coverage: int
    iteration: int
    errors: list[str]

    # Multi-agent fields
    agent_logs: list[dict[str, Any]]
    web_findings: list[dict[str, Any]]
    github_findings: list[dict[str, Any]]
    knowledge_findings: list[dict[str, Any]]
    verification: dict[str, Any]
    supervisor_decision: dict[str, Any]
    execution_status: str
    seen_calls: list[str]
