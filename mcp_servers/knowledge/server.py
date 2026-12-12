from mcp.server.fastmcp import FastMCP
from . import tools,prompts
mcp=FastMCP("Knowledge MCP",instructions="Local user document retrieval. Supported types: Markdown, TXT, PDF, JSON.",stateless_http=True,json_response=True,port=8003)
for f in [tools.search_documents,tools.read_document,tools.summarize_document,tools.ingest_document,tools.ingest_all_documents,tools.semantic_search]:mcp.tool()(f)
@mcp.resource("file://documents/{document_id}")
async def document_resource(document_id:str)->dict:return await tools.read_document(document_id)
mcp.prompt()(prompts.analyze_uploaded_document)
if __name__=="__main__":mcp.run(transport="streamable-http")
