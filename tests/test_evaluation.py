from __future__ import annotations

import json
import numpy as np
import pytest

from agent.evaluation.dataset import DEFAULT_EVAL_DATASET, EvalSample
from agent.evaluation.evaluator import evaluate_rag, save_evaluation_results
from mcp_servers.knowledge.rag import LocalRAGStore


def _embedder(texts: list[str]) -> np.ndarray:
    vecs = []
    for t in texts:
        tl = t.lower()
        v = np.array(
            [
                float("remote" in tl or "policy" in tl),
                float("api" in tl or "migration" in tl),
                float("orion" in tl or "architecture" in tl),
            ],
            dtype=np.float32,
        )
        if np.linalg.norm(v) == 0:
            v[0] = 0.1
        vecs.append(v)
    return np.vstack(vecs)


def test_dataset_structure():
    assert len(DEFAULT_EVAL_DATASET) >= 3
    for item in DEFAULT_EVAL_DATASET:
        assert item.question
        assert item.reference_answer
        assert item.expected_sources


@pytest.mark.asyncio
async def test_evaluate_rag_and_persistence(tmp_path, monkeypatch):
    async def fake_text(self, system, user):
        return "Evaluated answer " * 20

    monkeypatch.setattr("agent.ollama.GroqClient.text", fake_text)

    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "company_remote_work_policy.md").write_text("Remote work policy allows 3 days.", encoding="utf-8")

    store = LocalRAGStore(index_dir=tmp_path / "idx", embedder=_embedder)
    store.ingest_directory(docs_dir)

    dataset = [
        EvalSample(
            question="What is our company remote work policy?",
            reference_answer="3 days remote.",
            expected_sources=["company_remote_work_policy.md"],
        )
    ]

    out_dir = tmp_path / "evals"
    report = await evaluate_rag(dataset=dataset, store=store, top_k=2, output_dir=out_dir)

    assert report["dataset_size"] == 1
    assert report["metrics"]["source_hit_rate"] == 1.0
    assert report["metrics"]["avg_retrieval_score"] > 0.0
    assert "ragas" in report["metrics"]
    assert "deepeval" in report["metrics"]

    json_files = list(out_dir.glob("eval_*.json"))
    csv_files = list(out_dir.glob("eval_*.csv"))
    assert len(json_files) == 1
    assert len(csv_files) == 1

    saved = json.loads(json_files[0].read_text(encoding="utf-8"))
    assert saved["metrics"]["source_hit_rate"] == 1.0


@pytest.mark.asyncio
async def test_groq_evaluation_without_openai_key_preserves_error_reasons(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")

    async def fake_text(self, system, user):
        return ""  # Simulate empty/rate-limited LLM output

    monkeypatch.setattr("agent.ollama.GroqClient.text", fake_text)

    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "policy.md").write_text("Remote work policy.", encoding="utf-8")

    store = LocalRAGStore(index_dir=tmp_path / "idx", embedder=_embedder)
    store.ingest_directory(docs_dir)

    dataset = [EvalSample(question="Remote work?", reference_answer="Yes.", expected_sources=["policy.md"])]
    report = await evaluate_rag(dataset=dataset, store=store, top_k=1, output_dir=tmp_path / "evals")

    assert report["metrics"]["source_hit_rate"] == 1.0
    for v in report["metrics"]["ragas"].values():
        assert isinstance(v, str) and v.startswith("unavailable")
    for v in report["metrics"]["deepeval"].values():
        assert isinstance(v, str) and v.startswith("unavailable")


@pytest.mark.asyncio
async def test_groq_client_retries_429_and_recovers(monkeypatch):
    import httpx
    from agent.ollama import GroqClient

    attempts = {"n": 0}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, headers=None, json=None):
            attempts["n"] += 1
            req = httpx.Request("POST", url)
            if attempts["n"] < 3:
                return httpx.Response(429, request=req, headers={"Retry-After": "0"})
            return httpx.Response(200, request=req, json={"choices": [{"message": {"content": "recovered"}}]})

    async def fast_sleep(_):
        pass

    monkeypatch.setattr("agent.ollama.httpx.AsyncClient", FakeAsyncClient)
    monkeypatch.setattr("agent.ollama.asyncio.sleep", fast_sleep)
    res = await GroqClient().text("sys", "usr")
    assert res == "recovered"
    assert attempts["n"] == 3


@pytest.mark.asyncio
async def test_groq_client_retry_exhaustion_returns_none(monkeypatch):
    import httpx
    from agent.ollama import GroqClient

    class Always429Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, headers=None, json=None):
            req = httpx.Request("POST", url)
            return httpx.Response(429, request=req, headers={"Retry-After": "0"})

    async def fast_sleep(_):
        pass

    monkeypatch.setattr("agent.ollama.httpx.AsyncClient", Always429Client)
    monkeypatch.setattr("agent.ollama.asyncio.sleep", fast_sleep)
    res = await GroqClient().text("sys", "usr")
    assert res is None
