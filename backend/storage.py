from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _history_dir() -> Path:
    d = Path(os.getenv("DATA_DIR", "data")).resolve() / "research_history"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_id(research_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", research_id):
        raise ValueError("Invalid research ID")
    return research_id


def save_research_session(session: dict[str, Any]) -> Path:
    """Persist a completed research session to disk."""
    rid = _safe_id(str(session["id"]))
    payload = {
        "id": rid,
        "topic": session.get("topic", ""),
        "timestamp": session.get("timestamp") or datetime.now(timezone.utc).isoformat(),
        "status": session.get("status", "completed"),
        "execution_status": session.get("state", {}).get("execution_status", session.get("status", "completed")),
        "approved": session.get("approved"),
        "approval_required": session.get("approval_required", True),
        "state": session.get("state", {}),
        "trace": session.get("trace", []),
    }
    target = _history_dir() / f"{rid}.json"
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target


def list_research_history() -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Return (sessions_newest_first, malformed_errors) without duplicates."""
    hdir = _history_dir()
    seen: set[str] = set()
    sessions: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for p in hdir.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            rid = str(data.get("id") or p.stem)
            if rid in seen:
                continue
            seen.add(rid)
            sessions.append(
                {
                    "id": rid,
                    "topic": data.get("topic", ""),
                    "timestamp": data.get("timestamp", ""),
                    "status": data.get("status", "completed"),
                    "execution_status": data.get("execution_status", "completed"),
                    "approved": data.get("approved"),
                    "coverage": data.get("state", {}).get("coverage", len(data.get("state", {}).get("evidence", []))),
                }
            )
        except Exception as exc:
            errors.append({"filename": p.name, "error": str(exc)})

    sessions.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return sessions, errors


def get_research_session(research_id: str) -> dict[str, Any] | None:
    """Load a persisted research session by ID."""
    rid = _safe_id(research_id)
    target = _history_dir() / f"{rid}.json"
    if not target.exists():
        return None
    return json.loads(target.read_text(encoding="utf-8"))
