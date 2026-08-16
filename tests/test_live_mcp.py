import os
import pytest
from mcp_client.client import MCPResearchClient

@pytest.mark.asyncio
async def test_live_discovery():
    if os.getenv("RUN_LIVE_MCP_TESTS") != "1":
        pytest.skip("Start the four MCP services and set RUN_LIVE_MCP_TESTS=1")
    async with MCPResearchClient(timeout=10) as client:
        discovered = await client.discover()
    assert all(item["status"] == "connected" for item in discovered.values()), discovered
    assert len(discovered["github"]["tools"]) == 6
    assert len(discovered["workspace"]["prompts"]) == 3
