from __future__ import annotations
import json, os
from pathlib import Path
from pypdf import PdfReader
from mcp_servers.common import DATA_DIR, safe_id
from .rag import LocalRAGStore

DOCS=DATA_DIR/"documents"; DOCS.mkdir(parents=True,exist_ok=True)
_RAG_STORE: LocalRAGStore | None = None

def get_rag_store() -> LocalRAGStore:
    global _RAG_STORE
    if _RAG_STORE is None:
        _RAG_STORE = LocalRAGStore()
    return _RAG_STORE
def _path(document_id:str)->Path:
    document_id=safe_id(document_id)
    found=list(DOCS.glob(document_id+".*"))
    if not found: raise ValueError("Document not found")
    return found[0]
def _read(path:Path)->str:
    if path.suffix.lower()==".pdf": return "\n".join(p.extract_text() or "" for p in PdfReader(str(path)).pages)
    return path.read_text(encoding="utf-8")
async def search_documents(query:str,limit:int=10)->list[dict]:
    terms=set(query.lower().split()); results=[]
    for p in DOCS.iterdir():
        if p.is_file():
            txt=_read(p); score=sum(txt.lower().count(t) for t in terms)
            if score: results.append({"document_id":p.stem,"filename":p.name,"score":score,"snippet":txt[:500]})
    return sorted(results,key=lambda x:x["score"],reverse=True)[:limit]
async def read_document(document_id:str)->dict:
    p=_path(document_id); return {"document_id":p.stem,"filename":p.name,"content":_read(p)}
async def summarize_document(document_id:str,max_chars:int=1500)->dict:
    d=await read_document(document_id); return {**{k:v for k,v in d.items() if k!="content"},"summary":d["content"][:max_chars],"method":"extractive preview"}
async def ingest_document(document_id: str) -> dict:
    p = _path(document_id)
    return get_rag_store().ingest_file(p)
async def ingest_all_documents() -> dict:
    return get_rag_store().ingest_directory(DOCS)
async def semantic_search(query: str, top_k: int = 5) -> list[dict]:
    return get_rag_store().search(query, top_k=top_k)
