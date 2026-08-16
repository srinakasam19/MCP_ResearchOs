"""Groq-backed LLM client used for planning and report synthesis."""
from __future__ import annotations
import json, os
from pathlib import Path
import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

class GroqClient:
    def __init__(self):
        # Clean the key from any accidental spaces added in .env.
        self.groq_api_key = os.getenv("GROQ_API_KEY", "").split("=")[-1].strip(" '\"")
        self.base_url = "https://api.groq.com/openai/v1"
        self.model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        # A local or remote model must never block the interactive research flow
        # indefinitely. Callers fall back to deterministic planning/reporting.
        self.timeout = min(float(os.getenv("GROQ_TIMEOUT_SECONDS", "30.0")), 30.0)

    def _get_headers(self) -> dict:
        return {"Authorization": f"Bearer {self.groq_api_key}", "Content-Type": "application/json"}

    def _get_url(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _format_payload(self, system: str, user: str, json_mode: bool = False) -> dict:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user}
            ],
            "stream": False
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        return payload

    def _extract_content(self, response_data: dict) -> str:
        return response_data["choices"][0]["message"]["content"]

    async def json(self, system: str, user: str) -> dict | None:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(self.timeout, connect=2.0)) as client:
                response = await client.post(
                    self._get_url(),
                    headers=self._get_headers(),
                    json=self._format_payload(system, user, json_mode=True)
                )
                response.raise_for_status()
                content = self._extract_content(response.json())
                return json.loads(content)
        except Exception as e:
            print(f"LLM JSON Error: {e}")
            return None

    async def text(self, system: str, user: str) -> str | None:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(self.timeout, connect=2.0)) as client:
                response = await client.post(
                    self._get_url(),
                    headers=self._get_headers(),
                    json=self._format_payload(system, user, json_mode=False)
                )
                response.raise_for_status()
                return self._extract_content(response.json())
        except Exception as e:
            print(f"LLM Text Error: {e}")
            return None
