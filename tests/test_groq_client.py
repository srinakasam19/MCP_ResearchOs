from __future__ import annotations

import httpx
import pytest
from agent.ollama import GroqClient


def test_groq_client_configuration(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    client = GroqClient()
    assert client.base_url == "https://api.groq.com/openai/v1"
    assert client._get_url() == "https://api.groq.com/openai/v1/chat/completions"
    assert client.model == "openai/gpt-oss-20b"


@pytest.mark.asyncio
async def test_groq_client_handles_404_gracefully(monkeypatch):
    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, headers=None, json=None):
            req = httpx.Request("POST", url)
            return httpx.Response(404, request=req, json={"error": {"message": "model not found"}})

    monkeypatch.setattr("agent.ollama.httpx.AsyncClient", FakeAsyncClient)
    client = GroqClient()
    assert await client.json("sys", "usr") is None
    assert await client.text("sys", "usr") is None
