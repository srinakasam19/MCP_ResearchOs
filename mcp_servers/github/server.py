from mcp.server.fastmcp import FastMCP
from . import tools, prompts
mcp=FastMCP("GitHub MCP",instructions="Official GitHub API access for repositories, code, commits, and issues.",stateless_http=True,json_response=True,port=8002)
for f in [tools.search_repositories,tools.get_repository,tools.get_repository_readme,tools.get_recent_commits,tools.search_code,tools.get_issues]: mcp.tool()(f)
@mcp.resource("github://repo/{owner}/{repo}")
async def repo_resource(owner:str,repo:str)->dict: return await tools.get_repository(owner,repo)
@mcp.resource("github://repo/{owner}/{repo}/readme")
async def readme_resource(owner:str,repo:str)->dict: return await tools.get_repository_readme(owner,repo)
mcp.prompt()(prompts.analyze_repository);mcp.prompt()(prompts.compare_repositories)
if __name__=="__main__": mcp.run(transport="streamable-http")
