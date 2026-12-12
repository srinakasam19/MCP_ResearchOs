from __future__ import annotations

import os
from typing import Any
from .base import execute_mcp_actions, server_is_connected

OFFICIAL_REPOS: dict[str, tuple[str, str]] = {
    "langgraph": ("langchain-ai", "langgraph"),
    "crewai": ("crewAIInc", "crewAI"),
    "autogen": ("microsoft", "autogen"),
    "openai agents sdk": ("openai", "openai-agents-python"),
    "openai-agents": ("openai", "openai-agents-python"),
}


async def run_github_agent(
    client: Any,
    plan: dict[str, Any],
    capabilities: dict[str, Any],
    iteration: int,
    seen_calls: set[str],
) -> dict[str, Any]:
    """Specialized GitHub Analysis Agent using official repo metadata and public GitHub MCP tools."""
    if not server_is_connected(capabilities, "github"):
        return {
            "findings": [],
            "errors": ["github_agent: GitHub MCP server is unavailable"],
            "actions": [],
        }

    objective = plan.get("objective", "")
    entities = [str(e).strip() for e in plan.get("entities", []) if str(e).strip()]
    targets = entities[:4] if entities else [objective[:60]]

    actions: list[dict[str, Any]] = []
    if iteration == 0:
        for target in targets:
            official = OFFICIAL_REPOS.get(target.lower())
            if official:
                actions.append(
                    {
                        "server": "github",
                        "tool": "get_repository",
                        "arguments": {"owner": official[0], "repo": official[1]},
                    }
                )
            else:
                actions.append(
                    {
                        "server": "github",
                        "tool": "search_repositories",
                        "arguments": {"query": target, "limit": 3},
                    }
                )
    else:
        has_token = bool(os.getenv("GITHUB_TOKEN", "").strip())
        for target in targets[:2]:
            official = OFFICIAL_REPOS.get(target.lower())
            if official:
                actions.append(
                    {
                        "server": "github",
                        "tool": "get_repository_readme",
                        "arguments": {"owner": official[0], "repo": official[1]},
                    }
                )
                actions.append(
                    {
                        "server": "github",
                        "tool": "get_recent_commits",
                        "arguments": {"owner": official[0], "repo": official[1], "limit": 5},
                    }
                )
            elif has_token:
                actions.append(
                    {
                        "server": "github",
                        "tool": "search_code",
                        "arguments": {"query": target, "limit": 5},
                    }
                )

    findings, errors, executed = await execute_mcp_actions(client, actions, seen_calls, "github_agent")
    return {"findings": findings, "errors": errors, "actions": executed}
