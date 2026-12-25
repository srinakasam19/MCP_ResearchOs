from __future__ import annotations
import os
import httpx

class GitHubProvider:
    def __init__(self):
        self.base = "https://api.github.com"
        self.user_agent = "MCP-ResearchOS/1.0"

    def _headers(self, with_token: bool = True) -> dict:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": self.user_agent
        }
        token = os.getenv("GITHUB_TOKEN", "").strip()
        if with_token and token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    async def get(self, path: str, params: dict | None = None, raw_json: bool = True) -> object:
        # Try with token first
        async with httpx.AsyncClient(timeout=15, headers=self._headers(with_token=True)) as c:
            r = await c.get(self.base + path, params=params)
            
        # If token causes 401 Unauthorized or 403 Forbidden (invalid token), try without token
        if r.status_code in (401, 403) and os.getenv("GITHUB_TOKEN"):
            async with httpx.AsyncClient(timeout=15, headers=self._headers(with_token=False)) as c:
                r = await c.get(self.base + path, params=params)

        r.raise_for_status()
        return r.json() if raw_json else r.text


p = GitHubProvider()


def _repo(row: dict) -> dict:
    return {
        k: row.get(k)
        for k in [
            "full_name",
            "description",
            "html_url",
            "stargazers_count",
            "forks_count",
            "open_issues_count",
            "language",
            "updated_at",
            "created_at",
            "default_branch",
            "license",
            "archived"
        ]
    }


async def search_repositories(query: str, limit: int = 5) -> list[dict]:
    if not query.strip():
        raise ValueError("query is required")
    try:
        data = await p.get("/search/repositories", {"q": query, "per_page": min(limit, 20), "sort": "updated"})
        rows = data.get("items", [])
        return [_repo(x) for x in rows]
    except Exception as e:
        return [{"error": f"GitHub repo search failed: {e}"}]


async def get_repository(owner: str, repo: str) -> dict:
    try:
        data = await p.get(f"/repos/{owner}/{repo}")
        return _repo(data)
    except Exception as e:
        return {"error": f"Failed to get repository {owner}/{repo}: {e}"}


async def get_repository_readme(owner: str, repo: str) -> dict:
    try:
        raw = await p.get(f"/repos/{owner}/{repo}/readme", {"accept": "application/vnd.github.raw+json"})
        return {"repository": f"{owner}/{repo}", "content": raw if isinstance(raw, str) else str(raw)}
    except Exception as e:
        return {"repository": f"{owner}/{repo}", "content": f"Readme unavailable: {e}"}


async def get_recent_commits(owner: str, repo: str, limit: int = 10) -> list[dict]:
    try:
        rows = await p.get(f"/repos/{owner}/{repo}/commits", {"per_page": min(limit, 30)})
        if not isinstance(rows, list):
            return []
        return [
            {
                "sha": x.get("sha", ""),
                "message": x.get("commit", {}).get("message", "").split("\n")[0],
                "date": x.get("commit", {}).get("author", {}).get("date", ""),
                "url": x.get("html_url", "")
            }
            for x in rows
        ]
    except Exception as e:
        return [{"error": f"Failed to fetch commits: {e}"}]


async def search_code(query: str, limit: int = 10) -> list[dict]:
    try:
        data = await p.get("/search/code", {"q": query, "per_page": min(limit, 20)})
        rows = data.get("items", [])
        return [
            {
                "name": x.get("name", ""),
                "path": x.get("path", ""),
                "repository": x.get("repository", {}).get("full_name", ""),
                "url": x.get("html_url", "")
            }
            for x in rows
        ]
    except Exception as e:
        # Code search requires a valid authenticated token from GitHub
        return [{"info": "GitHub Code Search requires a valid personal access token in GITHUB_TOKEN.", "details": str(e)}]


async def get_issues(owner: str, repo: str, limit: int = 10) -> list[dict]:
    try:
        rows = await p.get(f"/repos/{owner}/{repo}/issues", {"state": "open", "per_page": min(limit, 30)})
        if not isinstance(rows, list):
            return []
        return [
            {
                "number": x.get("number"),
                "title": x.get("title"),
                "state": x.get("state"),
                "updated_at": x.get("updated_at"),
                "url": x.get("html_url")
            }
            for x in rows
            if "pull_request" not in x
        ]
    except Exception as e:
        return [{"error": f"Failed to fetch issues: {e}"}]
