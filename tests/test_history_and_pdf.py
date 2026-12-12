from __future__ import annotations

import io
from fastapi.testclient import TestClient
from pypdf import PdfReader

from backend.main import app, reports
from backend.pdf_export import generate_research_pdf
from backend.storage import get_research_session, list_research_history, save_research_session


def test_persistence_after_restart_and_pdf_export(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    reports.clear()

    session = {
        "id": "res-test-001",
        "topic": "Compare FastAPI and LangGraph",
        "timestamp": "2026-12-12T10:00:00+00:00",
        "status": "completed",
        "state": {
            "execution_status": "completed",
            "plan": {"methodology": "Multi-agent MCP research"},
            "report": "Executive Summary\nFastAPI and LangGraph complement each other well.",
            "evidence": [
                {
                    "server": "knowledge",
                    "tool": "semantic_search",
                    "output_summary": "FastAPI is an async web framework.",
                    "metadata": {"filename": "guide.md", "page": 1, "chunk_id": "guide::chunk_0", "score": 0.91},
                }
            ],
            "agent_logs": [{"agent": "web", "status": "completed"}],
            "coverage": 1,
        },
        "trace": [],
    }
    save_research_session(session)

    # Simulate restart: in-memory `reports` is empty
    assert get_research_session("res-test-001") is not None

    # Malformed file should be skipped gracefully
    (tmp_path / "research_history" / "broken.json").write_text("{bad json", encoding="utf-8")
    sessions, errs = list_research_history()
    assert len(sessions) == 1
    assert sessions[0]["id"] == "res-test-001"
    assert len(errs) == 1

    # API checks
    client = TestClient(app)
    r_hist = client.get("/api/research/history")
    assert r_hist.status_code == 200
    assert r_hist.json()["sessions"][0]["id"] == "res-test-001"

    r_det = client.get("/api/research/res-test-001")
    assert r_det.status_code == 200
    assert r_det.json()["topic"] == "Compare FastAPI and LangGraph"

    r_pdf = client.get("/api/research/res-test-001/pdf")
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"] == "application/pdf"
    assert r_pdf.content.startswith(b"%PDF-")

    reader = PdfReader(io.BytesIO(r_pdf.content))
    pdf_text = "\n".join(p.extract_text() or "" for p in reader.pages)
    assert "Compare FastAPI and LangGraph" in pdf_text
    assert "FastAPI and LangGraph complement each other well." in pdf_text
