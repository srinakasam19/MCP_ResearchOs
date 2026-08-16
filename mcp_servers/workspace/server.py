from mcp.server.fastmcp import FastMCP
from . import tools,prompts
mcp=FastMCP("Workspace MCP",instructions="Persistent local research documents, notes, and tasks. Creation is a side effect and requires application approval.",stateless_http=True,json_response=True,port=8004)
for f in [tools.create_document,tools.update_document,tools.list_documents,tools.create_note,tools.create_task]:mcp.tool()(f)
@mcp.resource("workspace://document/{item_id}")
async def document(item_id:str)->dict:return await tools.read_item("document",item_id)
@mcp.resource("workspace://note/{item_id}")
async def note(item_id:str)->dict:return await tools.read_item("note",item_id)
@mcp.resource("workspace://task/{item_id}")
async def task(item_id:str)->dict:return await tools.read_item("task",item_id)
for f in [prompts.create_research_report,prompts.create_executive_summary,prompts.create_literature_review]:mcp.prompt()(f)
if __name__=="__main__":mcp.run(transport="streamable-http")
