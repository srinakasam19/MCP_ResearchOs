from __future__ import annotations

import numpy as np
import pytest

from mcp_servers.knowledge.rag import LocalRAGStore, chunk_segments, extract_document_segments


def _deterministic_embedder(texts: list[str]) -> np.ndarray:
    """Fast, deterministic 4D bag-of-keywords embedder for unit tests."""
    vecs = []
    for t in texts:
        tl = t.lower()
        v = np.array(
            [
                float("fastapi" in tl or "api" in tl),
                float("langgraph" in tl or "agent" in tl),
                float("remote" in tl or "policy" in tl),
                float("faiss" in tl or "vector" in tl),
            ],
            dtype=np.float32,
        )
        if np.linalg.norm(v) == 0:
            v[0] = 0.1
        vecs.append(v)
    return np.vstack(vecs)


def test_chunking_and_metadata():
    segments = [{"text": "A" * 120, "page": 1}]
    chunks = chunk_segments(segments, document_id="doc1", filename="doc1.pdf", chunk_size=50, chunk_overlap=10)
    assert len(chunks) == 3
    assert chunks[0]["chunk_id"] == "doc1::chunk_0"
    assert chunks[1]["chunk_id"] == "doc1::chunk_1"
    assert chunks[0]["page"] == 1
    assert chunks[0]["filename"] == "doc1.pdf"


def test_ingestion_retrieval_and_persistence(tmp_path):
    docs_dir = tmp_path / "docs"
    idx_dir = tmp_path / "index"
    docs_dir.mkdir()

    (docs_dir / "policy.md").write_text("Company remote work policy allows 3 days remote.", encoding="utf-8")
    (docs_dir / "agents.txt").write_text("LangGraph orchestrates multi-agent workflows.", encoding="utf-8")

    store = LocalRAGStore(index_dir=idx_dir, chunk_size=200, chunk_overlap=20, embedder=_deterministic_embedder)
    res = store.ingest_directory(docs_dir)
    assert res["total_chunks"] == 2

    # Reload from disk
    reloaded = LocalRAGStore(index_dir=idx_dir, chunk_size=200, chunk_overlap=20, embedder=_deterministic_embedder)
    hits = reloaded.search("remote work policy", top_k=1)
    assert len(hits) == 1
    assert hits[0]["document_id"] == "policy"
    assert hits[0]["filename"] == "policy.md"
    assert hits[0]["chunk_id"] == "policy::chunk_0"
    assert hits[0]["score"] > 0.5


def test_duplicate_and_update_handling(tmp_path):
    docs_dir = tmp_path / "docs"
    idx_dir = tmp_path / "index"
    docs_dir.mkdir()
    f = docs_dir / "guide.txt"
    f.write_text("FastAPI is a modern web framework.", encoding="utf-8")

    store = LocalRAGStore(index_dir=idx_dir, embedder=_deterministic_embedder)
    first = store.ingest_file(f)
    assert first["status"] == "ingested"

    dup = store.ingest_file(f)
    assert dup["status"] == "unchanged"

    f.write_text("FAISS is a vector similarity search library.", encoding="utf-8")
    upd = store.ingest_file(f)
    assert upd["status"] == "ingested"
    hits = store.search("vector search", top_k=1)
    assert "FAISS" in hits[0]["text"]


def test_empty_results_and_invalid_documents(tmp_path):
    store = LocalRAGStore(index_dir=tmp_path / "index", embedder=_deterministic_embedder)
    assert store.search("anything") == []
    assert store.search("   ") == []

    bad_file = tmp_path / "bad.exe"
    bad_file.write_text("binary", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported document type"):
        extract_document_segments(bad_file)

    empty_file = tmp_path / "empty.txt"
    empty_file.write_text("   ", encoding="utf-8")
    with pytest.raises(ValueError, match="no extractable text"):
        extract_document_segments(empty_file)
