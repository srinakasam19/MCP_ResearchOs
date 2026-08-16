import pytest
from mcp_servers.workspace import tools
@pytest.mark.asyncio
async def test_workspace_document_roundtrip(tmp_path,monkeypatch):
    monkeypatch.setattr(tools,"STORE",tmp_path)
    created=await tools.create_document("Test","content")
    assert (await tools.update_document(created["id"],"updated"))["content"]=="updated"
    assert len(await tools.list_documents())==1
