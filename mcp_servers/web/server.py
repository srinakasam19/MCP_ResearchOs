from mcp.server.fastmcp import FastMCP
from . import tools, resources, prompts
mcp = FastMCP("Web Research MCP", instructions="Live web research with structured, attributable results.", stateless_http=True, json_response=True, port=8001)
mcp.tool()(tools.search_web); mcp.tool()(tools.fetch_webpage); mcp.tool()(tools.search_news); mcp.tool()(tools.extract_article)
@mcp.resource("web://about")
def about() -> str: return resources.SERVER_INFO
@mcp.resource("web://usage")
def usage() -> str: return resources.USAGE
mcp.prompt()(prompts.evaluate_sources); mcp.prompt()(prompts.research_brief)
if __name__ == "__main__": mcp.run(transport="streamable-http")
