from __future__ import annotations
import json, uuid
from datetime import datetime, timezone
from pathlib import Path
from mcp_servers.common import DATA_DIR,safe_id
STORE=DATA_DIR/"workspace";STORE.mkdir(parents=True,exist_ok=True)
def _file(kind:str):return STORE/f"{kind}.json"
def _load(kind:str):
    p=_file(kind); return json.loads(p.read_text()) if p.exists() else {}
def _save(kind:str, data:dict):_file(kind).write_text(json.dumps(data,indent=2))
def _create(kind:str,title:str,content:str="",metadata:dict|None=None)->dict:
    if not title.strip():raise ValueError("title is required")
    rows=_load(kind); id=str(uuid.uuid4()); item={"id":id,"title":title,"content":content,"metadata":metadata or {},"created_at":datetime.now(timezone.utc).isoformat(),"updated_at":datetime.now(timezone.utc).isoformat()};rows[id]=item;_save(kind,rows);return item
async def create_document(title:str,content:str,metadata:dict|None=None)->dict:return _create("document",title,content,metadata)
async def update_document(document_id:str,content:str,title:str|None=None)->dict:
    rows=_load("document");document_id=safe_id(document_id)
    if document_id not in rows:raise ValueError("Document not found")
    rows[document_id]["content"]=content;rows[document_id]["updated_at"]=datetime.now(timezone.utc).isoformat()
    if title:rows[document_id]["title"]=title
    _save("document",rows);return rows[document_id]
async def list_documents()->list[dict]:return list(_load("document").values())
async def create_note(title:str,content:str)->dict:return _create("note",title,content)
async def create_task(title:str,description:str="",status:str="todo")->dict:return _create("task",title,description,{"status":status})
async def read_item(kind:str,item_id:str)->dict:
    rows=_load(kind);item_id=safe_id(item_id)
    if item_id not in rows:raise ValueError(f"{kind} not found")
    return rows[item_id]
