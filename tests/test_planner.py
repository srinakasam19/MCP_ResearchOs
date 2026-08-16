import pytest
from agent.planner import create_plan,select_actions
from agent.ollama import GroqClient
@pytest.mark.asyncio
async def test_dynamic_selector_uses_discovery_metadata(monkeypatch):
    async def unavailable(*args, **kwargs): return None
    monkeypatch.setattr(GroqClient, "json", unavailable)
    caps={"x":{"status":"connected","tools":[{"name":"search_web","description":"search web","inputSchema":{}}]},"y":{"status":"unavailable","tools":[]}}
    plan=await create_plan("Compare LangGraph and CrewAI")
    assert (await select_actions(plan,caps,0))[0]["server"]=="x"
