from __future__ import annotations

import os
from pathlib import Path
from pydantic import BaseModel, Field

DATA_DIR = Path(os.getenv("DATA_DIR", "data")).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)

class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str = ""
    source: str
    timestamp: str | None = None
    reliability: str = Field(default="secondary")

def safe_id(value: str) -> str:
    if not value or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in value):
        raise ValueError("Identifier may contain only letters, digits, hyphens, and underscores")
    return value
