"""Groq-backed LLM client used for planning and report synthesis."""
from __future__ import annotations
import asyncio, json, os
from pathlib import Path
import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

class GroqClient:
    def __init__(self):
        # Clean the key from any accidental spaces added in .env.
        self.groq_api_key = os.getenv("GROQ_API_KEY", "").split("=")[-1].strip(" '\"")
        self.base_url = "https://api.groq.com/openai/v1"
        self.model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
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

    async def _post_with_retry(self, payload: dict, max_retries: int = 3, base_delay: float = 1.0) -> dict:
        last_exc: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(self.timeout, connect=2.0)) as client:
                    response = await client.post(
                        self._get_url(),
                        headers=self._get_headers(),
                        json=payload,
                    )
                    if response.status_code == 429 or response.status_code >= 500:
                        if attempt < max_retries:
                            retry_after = response.headers.get("Retry-After")
                            delay = float(retry_after) if retry_after and retry_after.isdigit() else base_delay * (2 ** attempt)
                            await asyncio.sleep(min(delay, 10.0))
                            continue
                    response.raise_for_status()
                    return response.json()
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                if attempt < max_retries:
                    await asyncio.sleep(min(base_delay * (2 ** attempt), 10.0))
                    continue
                raise
            except Exception:
                raise
        if last_exc:
            raise last_exc
        raise RuntimeError("Groq request failed after retries")

    async def json(self, system: str, user: str) -> dict | None:
        try:
            data = await self._post_with_retry(self._format_payload(system, user, json_mode=True))
            content = self._extract_content(data)
            return json.loads(content)
        except Exception as e:
            print(f"LLM JSON Error: {e}")
            return None

    async def text(self, system: str, user: str) -> str | None:
        try:
            data = await self._post_with_retry(self._format_payload(system, user, json_mode=False))
            return self._extract_content(data)
        except Exception as e:
            print(f"LLM Text Error: {e}")
            return None

    def text_sync(self, system: str, user: str) -> str | None:
        """Synchronous text completion for libraries with synchronous hooks."""
        try:
            with httpx.Client(timeout=httpx.Timeout(self.timeout, connect=2.0)) as client:
                response = client.post(
                    self._get_url(),
                    headers=self._get_headers(),
                    json=self._format_payload(system, user, json_mode=False),
                )
                response.raise_for_status()
                return self._extract_content(response.json())
        except Exception as e:
            print(f"LLM Text Error: {e}")
            return None
