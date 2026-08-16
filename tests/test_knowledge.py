import pytest
from mcp_servers.knowledge import tools
@pytest.mark.asyncio
async def test_document_search(tmp_path,monkeypatch):
    monkeypatch.setattr(tools,"DOCS",tmp_path);(tmp_path/"brief.txt").write_text("LangGraph is a stateful agent framework")
    assert (await tools.search_documents("LangGraph"))[0]["document_id"]=="brief"
