from __future__ import annotations

from typing import Any
from .base import execute_mcp_actions, server_is_connected


async def run_web_agent(
    client: Any,
    plan: dict[str, Any],
    capabilities: dict[str, Any],
    iteration: int,
    seen_calls: set[str],
) -> dict[str, Any]:
    """Specialized Web Research Agent using Web MCP tools."""
    if not server_is_connected(capabilities, "web"):
        return {
            "findings": [],
            "errors": ["web_agent: Web MCP server is unavailable"],
            "actions": [],
        }

    objective = plan.get("objective", "")
    entities = [str(e).strip() for e in plan.get("entities", []) if str(e).strip()]
    targets = entities[:3] if entities else [objective[:80]]

    actions: list[dict[str, Any]] = []
    if iteration == 0:
        for target in targets:
            actions.append(
                {
                    "server": "web",
                    "tool": "search_web",
                    "arguments": {"query": f"{target} {objective[:50]}".strip(), "limit": 5},
                }
            )
    else:
        for target in targets[:2]:
            actions.append(
                {
                    "server": "web",
                    "tool": "search_news",
                    "arguments": {"query": target, "limit": 5},
                }
            )
        actions.append(
            {
                "server": "web",
                "tool": "search_web",
                "arguments": {"query": f"{objective[:70]} documentation architecture", "limit": 5},
            }
        )

    findings, errors, executed = await execute_mcp_actions(client, actions, seen_calls, "web_agent")
    return {"findings": findings, "errors": errors, "actions": executed}
