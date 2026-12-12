from __future__ import annotations

import json
from typing import Any


def make_call_key(server: str, tool: str, arguments: dict[str, Any]) -> str:
    """Create a deterministic key for deduplicating MCP tool calls."""
    return f"{server}.{tool}:{json.dumps(arguments, sort_keys=True, default=str)}"


async def execute_mcp_actions(
    client: Any,
    actions: list[dict[str, Any]],
    seen_calls: set[str],
    agent_name: str,
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    """Execute MCP tool actions with deduplication and graceful error handling."""
    findings: list[dict[str, Any]] = []
    errors: list[str] = []
    executed_actions: list[dict[str, Any]] = []

    for action in actions:
        server = action.get("server", "")
        tool = action.get("tool", "")
        arguments = action.get("arguments", {})
        if not isinstance(arguments, dict):
            arguments = {}

        key = make_call_key(server, tool, arguments)
        if key in seen_calls:
            continue
        seen_calls.add(key)
        executed_actions.append({"server": server, "tool": tool, "arguments": arguments})

        try:
            result = await client.call_tool(server=server, tool=tool, arguments=arguments)
        except Exception as exc:
            errors.append(f"{agent_name}:{server}.{tool}: {exc}")
            continue

        if isinstance(result, dict) and "error" in result:
            errors.append(f"{agent_name}:{server}.{tool}: {result['error']}")
            continue

        content_list = result.get("content", []) if isinstance(result, dict) else [str(result)]
        summary = "\n".join(str(item) for item in content_list)[:3000]
        findings.append(
            {
                "agent": agent_name,
                "server": server,
                "tool": tool,
                "arguments": arguments,
                "output_summary": summary,
                "source": f"MCP:{server}.{tool}",
            }
        )

    return findings, errors, executed_actions


def server_is_connected(capabilities: dict[str, Any], server_name: str) -> bool:
    info = capabilities.get(server_name, {})
    return info.get("status") == "connected"
