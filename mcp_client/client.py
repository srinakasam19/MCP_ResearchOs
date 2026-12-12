from __future__ import annotations
import asyncio, yaml
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from .tracing import Trace

class MCPResearchClient:
    """The only boundary used by the agent to communicate with MCP servers."""
    def __init__(self, config_path="config.yaml", timeout=20):
        self.config = yaml.safe_load(Path(config_path).read_text())["servers"]
        self.timeout = timeout
        self.sessions = {} # format: { name: { "session": ClientSession, "stack": AsyncExitStack } }
        self.trace = Trace()
        # Per-server locks prevent concurrent reconnect races when
        # asyncio.gather fires multiple tool calls to the same server.
        self._locks: dict[str, asyncio.Lock] = {}

    async def connect_server(self, name: str, timeout: float | None = None) -> bool:
        if name in self.sessions:
            return True
        cfg = self.config.get(name)
        if not cfg or cfg.get("transport") != "streamable_http":
            return False
        
        conn_timeout = timeout if timeout is not None else self.timeout
        stack = AsyncExitStack()
        
        async def _connect():
            read, write, _ = await stack.enter_async_context(streamable_http_client(cfg["url"]))
            s = await stack.enter_async_context(ClientSession(read, write))
            await s.initialize()
            return s

        start = asyncio.get_running_loop().time()
        try:
            # Wrap the entire context handshake and session initialization in timeout
            session = await asyncio.wait_for(_connect(), conn_timeout)
            self.sessions[name] = {"session": session, "stack": stack}
            return True
        except BaseException as e:
            # Close the stack immediately on failure, suppressing any cleanup exception groups
            try:
                await stack.aclose()
            except BaseException:
                pass
            duration = int((asyncio.get_running_loop().time() - start) * 1000)
            self.trace.add(
                server=name,
                tool="connect",
                arguments_summary="",
                duration_ms=duration,
                status="error",
                error=self._safe_error(e)
            )
            return False

    async def __aenter__(self):
        # Startup connections are lazy; non-blocking to prevent app hang
        return self

    async def __aexit__(self, *args):
        await self.aclose()

    async def aclose(self):
        for name, item in list(self.sessions.items()):
            try:
                await item["stack"].aclose()
            except BaseException:
                pass
        self.sessions.clear()

    def _safe_error(self, e: Exception) -> str:
        err_str = str(e)
        if "TaskGroup" in err_str or "ConnectError" in err_str or "connection attempts failed" in err_str or "10061" in err_str:
            return "Connection refused: MCP server is not running or port is closed."
        if "Cancelled by" in err_str or "Timeout" in err_str or "timeout" in err_str.lower():
            return "Connection timeout: MCP server is not running or unresponsive."
        if "403" in err_str and ("github" in err_str.lower() or "api.github.com" in err_str):
            return "GitHub API rate limit exceeded. Please set a valid GITHUB_TOKEN in your .env file to authorize requests."
        return err_str[:300]

    async def discover(self) -> dict:
        output = {}
        for name in self.config:
            cfg = self.config.get(name)
            if not cfg or cfg.get("transport") != "streamable_http":
                output[name] = {
                    "status": "unavailable",
                    "transport": cfg.get("transport") if cfg else "unknown",
                    "tools": [],
                    "resources": [],
                    "prompts": []
                }
                continue

            stack = AsyncExitStack()
            start = asyncio.get_running_loop().time()
            try:
                async def _connect_and_list():
                    read, write, _ = await stack.enter_async_context(streamable_http_client(cfg["url"]))
                    s = await stack.enter_async_context(ClientSession(read, write))
                    await s.initialize()
                    tools = await s.list_tools()
                    prompts = await s.list_prompts()
                    try:
                        res_list = await s.list_resources()
                        static_res = [{"uriTemplate": str(x.uri), "name": x.name, "description": x.description} for x in getattr(res_list, "resources", [])]
                    except Exception:
                        static_res = []
                    try:
                        tpl_list = await s.list_resource_templates()
                        template_res = [{"uriTemplate": x.uriTemplate, "name": x.name, "description": x.description} for x in getattr(tpl_list, "resourceTemplates", [])]
                    except Exception:
                        template_res = []
                    return tools, prompts, static_res + template_res

                tools, prompts, all_resources = await asyncio.wait_for(_connect_and_list(), min(self.timeout, 10.0))
                output[name] = {
                    "status": "connected",
                    "transport": cfg["transport"],
                    "tools": [{"name": x.name, "description": x.description, "inputSchema": x.inputSchema} for x in tools.tools],
                    "resources": all_resources,
                    "prompts": [{"name": x.name, "description": x.description, "arguments": [a.model_dump() for a in (x.arguments or [])]} for x in prompts.prompts]
                }
            except BaseException as e:
                duration = int((asyncio.get_running_loop().time() - start) * 1000)
                err_msg = self._safe_error(e)
                self.trace.add(
                    server=name,
                    tool="connect",
                    arguments_summary="",
                    duration_ms=duration,
                    status="error",
                    error=err_msg
                )
                output[name] = {
                    "status": "unavailable",
                    "transport": cfg["transport"],
                    "error": err_msg,
                    "tools": [],
                    "resources": [],
                    "prompts": []
                }
            finally:
                try:
                    await stack.aclose()
                except BaseException:
                    pass
        return output

    def _lock_for(self, server: str) -> asyncio.Lock:
        """Return (or create) the per-server lock."""
        if server not in self._locks:
            self._locks[server] = asyncio.Lock()
        return self._locks[server]

    async def _ensure_session(self, server: str) -> bool:
        """Return True if a healthy session exists, reconnecting if the cached one is stale.

        A per-server lock guarantees that when asyncio.gather fires N concurrent
        tool calls to the same server, only one coroutine performs the health-check
        / reconnect while the others wait — avoiding the race that previously
        caused all of them to time out.
        """
        async with self._lock_for(server):
            if server in self.sessions:
                # Quick health-check: a stale session throws immediately
                try:
                    s = self.sessions[server]["session"]
                    await asyncio.wait_for(s.list_tools(), timeout=3.0)
                    return True
                except Exception:
                    # Session is dead — close it and fall through to reconnect
                    try:
                        await self.sessions[server]["stack"].aclose()
                    except Exception:
                        pass
                    del self.sessions[server]
            return await self.connect_server(server)

    async def call_tool(self, server: str, tool: str, arguments: dict[str, Any]) -> dict:
        call_timeout = max(self.timeout, 30)
        start = asyncio.get_running_loop().time()
        cfg = self.config.get(server)
        if not cfg or cfg.get("transport") != "streamable_http":
            err = "MCP server unavailable"
            self.trace.add(
                server=server,
                tool=tool,
                arguments_summary=str(arguments)[:240],
                duration_ms=0,
                status="error",
                error=err,
            )
            return {"error": err}

        stack = AsyncExitStack()
        try:
            async def _invoke():
                read, write, _ = await stack.enter_async_context(streamable_http_client(cfg["url"]))
                s = await stack.enter_async_context(ClientSession(read, write))
                await s.initialize()
                return await s.call_tool(tool, arguments)

            result = await asyncio.wait_for(_invoke(), call_timeout)
            content = [getattr(x, "text", str(x)) for x in result.content]
            if getattr(result, "isError", False):
                raise RuntimeError("; ".join(content))

            data = {"content": content, "structured_content": getattr(result, "structuredContent", None)}
            self.trace.add(
                server=server,
                tool=tool,
                arguments_summary=str(arguments)[:240],
                duration_ms=int((asyncio.get_running_loop().time() - start) * 1000),
                status="success",
                result_summary=(content[0] if content else "success")[:240],
            )
            return data
        except BaseException as e:
            err = self._safe_error(e)
            self.trace.add(
                server=server,
                tool=tool,
                arguments_summary=str(arguments)[:240],
                duration_ms=int((asyncio.get_running_loop().time() - start) * 1000),
                status="error",
                error=err,
            )
            return {"error": err}
        finally:
            try:
                await stack.aclose()
            except BaseException:
                pass

    async def read_resource(self, server: str, uri: str) -> dict:
        try:
            if server not in self.sessions:
                await self.connect_server(server)
            if server not in self.sessions:
                return {"error": "MCP server unavailable"}
            
            s = self.sessions[server]["session"]
            r = await asyncio.wait_for(s.read_resource(uri), self.timeout)
            return {"contents": [getattr(x, "text", str(x)) for x in r.contents]}
        except Exception as e:
            return {"error": self._safe_error(e)}

    async def get_prompt(self, server: str, name: str, arguments: dict) -> dict:
        try:
            if server not in self.sessions:
                await self.connect_server(server)
            if server not in self.sessions:
                return {"error": "MCP server unavailable"}
            
            s = self.sessions[server]["session"]
            r = await asyncio.wait_for(s.get_prompt(name, arguments), self.timeout)
            return {"description": r.description, "messages": [x.model_dump() for x in r.messages]}
        except Exception as e:
            return {"error": self._safe_error(e)}
