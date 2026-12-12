from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable

import faiss
import numpy as np
from pypdf import PdfReader

from mcp_servers.common import DATA_DIR, safe_id

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}
DEFAULT_EMBEDDING_MODEL = os.getenv("RAG_EMBEDDING_MODEL", "all-MiniLM-L6-v2")
DEFAULT_CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "500"))
DEFAULT_CHUNK_OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "100"))
DEFAULT_INDEX_DIR = Path(os.getenv("RAG_INDEX_DIR", str(DATA_DIR / "rag_index"))).resolve()


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract_document_segments(path: Path) -> list[dict[str, Any]]:
    """Extract text segments with optional page numbers from PDF, TXT, or MD files."""
    if not path.exists() or not path.is_file():
        raise ValueError(f"Document not found: {path}")
    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported document type '{ext}'. Supported: {sorted(SUPPORTED_EXTENSIONS)}")

    segments: list[dict[str, Any]] = []
    if ext == ".pdf":
        reader = PdfReader(str(path))
        for page_num, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                segments.append({"text": text, "page": page_num})
    else:
        text = path.read_text(encoding="utf-8").strip()
        if text:
            segments.append({"text": text, "page": None})

    if not segments:
        raise ValueError(f"Document contains no extractable text: {path.name}")
    return segments


def chunk_segments(
    segments: list[dict[str, Any]],
    document_id: str,
    filename: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[dict[str, Any]]:
    """Split extracted segments into overlapping chunks with stable IDs."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and < chunk_size")

    chunks: list[dict[str, Any]] = []
    step = chunk_size - chunk_overlap
    chunk_idx = 0

    for seg in segments:
        text = seg["text"]
        page = seg.get("page")
        start = 0
        while start < len(text):
            piece = text[start : start + chunk_size].strip()
            if piece:
                chunks.append(
                    {
                        "chunk_id": f"{document_id}::chunk_{chunk_idx}",
                        "document_id": document_id,
                        "filename": filename,
                        "page": page,
                        "text": piece,
                    }
                )
                chunk_idx += 1
            if start + chunk_size >= len(text):
                break
            start += step

    return chunks


class LocalRAGStore:
    """Persistent FAISS-backed semantic RAG store."""

    def __init__(
        self,
        index_dir: Path = DEFAULT_INDEX_DIR,
        embedding_model: str = DEFAULT_EMBEDDING_MODEL,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
        embedder: Callable[[list[str]], np.ndarray] | None = None,
    ):
        self.index_dir = Path(index_dir)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.index_dir / "index.faiss"
        self.meta_path = self.index_dir / "metadata.json"

        self.embedding_model_name = embedding_model
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._custom_embedder = embedder
        self._st_model = None

        self.chunks: list[dict[str, Any]] = []
        self.doc_hashes: dict[str, str] = {}
        self.index: faiss.IndexFlatIP | None = None
        self.load()

    def _get_embedder(self) -> Callable[[list[str]], np.ndarray]:
        if self._custom_embedder is not None:
            return self._custom_embedder
        if self._st_model is None:
            from sentence_transformers import SentenceTransformer

            self._st_model = SentenceTransformer(self.embedding_model_name)

        def _encode(texts: list[str]) -> np.ndarray:
            vecs = self._st_model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
            return np.asarray(vecs, dtype=np.float32)

        return _encode

    def _embed(self, texts: list[str]) -> np.ndarray:
        vecs = np.asarray(self._get_embedder()(texts), dtype=np.float32)
        if vecs.ndim == 1:
            vecs = vecs.reshape(1, -1)
        faiss.normalize_L2(vecs)
        return vecs

    def _rebuild_index(self) -> None:
        if not self.chunks:
            self.index = None
            return
        vecs = self._embed([c["text"] for c in self.chunks])
        dim = vecs.shape[1]
        self.index = faiss.IndexFlatIP(dim)
        self.index.add(vecs)

    def save(self) -> None:
        payload = {
            "embedding_model": self.embedding_model_name,
            "chunk_size": self.chunk_size,
            "chunk_overlap": self.chunk_overlap,
            "doc_hashes": self.doc_hashes,
            "chunks": self.chunks,
        }
        self.meta_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        if self.index is not None:
            faiss.write_index(self.index, str(self.index_path))
        elif self.index_path.exists():
            self.index_path.unlink()

    def load(self) -> None:
        if self.meta_path.exists():
            data = json.loads(self.meta_path.read_text(encoding="utf-8"))
            self.doc_hashes = data.get("doc_hashes", {})
            self.chunks = data.get("chunks", [])
        else:
            self.doc_hashes = {}
            self.chunks = []

        if self.index_path.exists() and self.chunks:
            self.index = faiss.read_index(str(self.index_path))
        else:
            self.index = None

    def ingest_file(self, path: Path) -> dict[str, Any]:
        doc_id = safe_id(path.stem)
        content_hash = _file_hash(path)

        if self.doc_hashes.get(doc_id) == content_hash:
            return {"document_id": doc_id, "filename": path.name, "status": "unchanged", "chunks": 0}

        segments = extract_document_segments(path)
        new_chunks = chunk_segments(
            segments,
            document_id=doc_id,
            filename=path.name,
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
        )

        # Remove any previous chunks for this document_id (handles updates)
        self.chunks = [c for c in self.chunks if c["document_id"] != doc_id]
        self.chunks.extend(new_chunks)
        self.doc_hashes[doc_id] = content_hash

        self._rebuild_index()
        self.save()
        return {"document_id": doc_id, "filename": path.name, "status": "ingested", "chunks": len(new_chunks)}

    def ingest_directory(self, docs_dir: Path) -> dict[str, Any]:
        results = []
        for p in sorted(docs_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS:
                results.append(self.ingest_file(p))
        return {"ingested_files": results, "total_chunks": len(self.chunks)}

    def search(self, query: str, top_k: int = 5, min_score: float = 0.0) -> list[dict[str, Any]]:
        if not query.strip() or self.index is None or not self.chunks:
            return []
        k = min(max(top_k, 1), len(self.chunks))
        q_vec = self._embed([query])
        scores, indices = self.index.search(q_vec, k)
        results: list[dict[str, Any]] = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(self.chunks):
                continue
            if float(score) < min_score:
                continue
            chunk = self.chunks[idx]
            results.append(
                {
                    "chunk_id": chunk["chunk_id"],
                    "document_id": chunk["document_id"],
                    "filename": chunk["filename"],
                    "page": chunk.get("page"),
                    "score": round(float(score), 4),
                    "text": chunk["text"],
                }
            )
        return results
