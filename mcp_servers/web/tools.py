from __future__ import annotations
import os
import re
import urllib.parse
from datetime import datetime, timezone
import httpx
from mcp_servers.common import SearchResult

class WebProvider:
    """Provider boundary: replace this class to use Brave, Tavily, etc. without changing MCP."""
    async def search(self, query: str, news: bool = False) -> list[dict]: raise NotImplementedError
    async def fetch(self, url: str) -> str: raise NotImplementedError

class DuckDuckGoProvider(WebProvider):
    async def search(self, query: str, news: bool = False) -> list[dict]:
        endpoint = "https://html.duckduckgo.com/html/"
        async with httpx.AsyncClient(timeout=10, follow_redirects=True, headers={"User-Agent":"MCP-ResearchOS/0.1"}) as c:
            response = await c.post(endpoint, data={"q": query + (" news" if news else "")})
            response.raise_for_status()
        pairs = re.findall(r'nofollow" class="result__a" href="(.*?)".*?>(.*?)</a>.*?result__snippet.*?>(.*?)</', response.text, re.S)
        return [{"url": re.sub(r"<.*?>", "", u), "title": re.sub(r"<.*?>", "", t), "snippet": re.sub(r"<.*?>", "", s)} for u,t,s in pairs[:8]]

    async def fetch(self, url: str) -> str:
        if not url.startswith(("https://", "http://")): raise ValueError("Only http(s) URLs are allowed")
        async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent":"MCP-ResearchOS/0.1"}) as c:
            r = await c.get(url); r.raise_for_status()
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))[:30000]

class YahooProvider(WebProvider):
    async def search(self, query: str, news: bool = False) -> list[dict]:
        url = f"https://search.yahoo.com/search?p={urllib.parse.quote(query)}"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
        async with httpx.AsyncClient(timeout=10, follow_redirects=True, headers=headers) as c:
            response = await c.get(url)
            response.raise_for_status()
        
        pattern = r'<a[^>]*href="([^"]+)"[^>]*>[^<]*<div[^>]*>.*?<h3[^>]*class="title[^"]*"[^>]*>.*?<span[^>]*>(.*?)</span></h3></a>.*?<div class="compText [^"]+">(.*?)</div>'
        results = re.findall(pattern, response.text, re.S)
        
        out = []
        for href, title_html, snippet_html in results:
            title = re.sub(r'<[^>]+>', '', title_html).strip()
            snippet = re.sub(r'<[^>]+>', '', snippet_html).strip()
            
            real_url = href
            ru_match = re.search(r'/RU=([^/]+)/', href)
            if ru_match:
                real_url = urllib.parse.unquote(ru_match.group(1))
            
            # Filter out Yahoo internal links
            if any(x in real_url for x in ["yahoo.com", "yimg.com", "search.yahoo.com"]):
                continue
                
            out.append({"url": real_url, "title": title, "snippet": snippet})
        return out

    async def fetch(self, url: str) -> str:
        # Re-use DDG fetch or standard httpx fetch
        if not url.startswith(("https://", "http://")): raise ValueError("Only http(s) URLs are allowed")
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
        async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers=headers) as c:
            r = await c.get(url); r.raise_for_status()
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))[:30000]

class TavilyProvider(WebProvider):
    async def search(self, query: str, news: bool = False) -> list[dict]:
        api_key = os.getenv("TAVILY_API_KEY", "").strip()
        if not api_key:
            return []
        payload = {
            "api_key": api_key,
            "query": query,
            "topic": "news" if news else "general",
            "max_results": 8,
        }
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post("https://api.tavily.com/search", json=payload)
            r.raise_for_status()
            rows = r.json().get("results", [])
        return [{"url": x.get("url", ""), "title": x.get("title", ""), "snippet": x.get("content", "")[:500]} for x in rows]


class RobustWebProvider(WebProvider):
    def __init__(self):
        self.tavily = TavilyProvider()
        self.ddg = DuckDuckGoProvider()
        self.yahoo = YahooProvider()

    async def search(self, query: str, news: bool = False) -> list[dict]:
        try:
            results = await self.tavily.search(query, news)
            if results:
                return results
        except Exception:
            pass

        try:
            results = await self.ddg.search(query, news)
            if results:
                return results
        except Exception:
            pass
        
        try:
            return await self.yahoo.search(query, news)
        except Exception:
            return []

    async def fetch(self, url: str) -> str:
        try:
            return await self.ddg.fetch(url)
        except Exception:
            return await self.yahoo.fetch(url)

provider: WebProvider = RobustWebProvider()

async def search_web(query: str, limit: int = 5) -> list[dict]:
    if not query.strip(): raise ValueError("query is required")
    rows = await provider.search(query)
    now = datetime.now(timezone.utc).isoformat()
    return [SearchResult(**r, source="Web Search", timestamp=now).model_dump() for r in rows[:min(limit,10)]]

async def search_news(query: str, limit: int = 5) -> list[dict]:
    rows = await provider.search(query, news=True)
    return [SearchResult(**r, source="Web Search News", timestamp=datetime.now(timezone.utc).isoformat()).model_dump() for r in rows[:min(limit,10)]]

async def fetch_webpage(url: str) -> dict: return {"url":url, "content":await provider.fetch(url)}
async def extract_article(url: str) -> dict:
    content = await provider.fetch(url)
    return {"url":url, "article":content, "extraction":"basic HTML text extraction"}
