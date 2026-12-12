from __future__ import annotations

import re
from typing import Any
from fpdf import FPDF


def _clean_text(text: str) -> str:
    """Normalize Unicode box-drawing and unsupported glyphs for Latin-1 PDF fonts."""
    if not text:
        return ""
    replacements = {
        "\u2554": "+", "\u2557": "+", "\u255a": "+", "\u255d": "+",
        "\u2550": "=", "\u2551": "|", "\u2500": "-", "\u2022": "*",
        "\u2014": "--", "\u2013": "-", "\u2012": "-", "\u2011": "-", "\u2010": "-",
        "\u2015": "--", "\u2212": "-", "\u2026": "...", "\u00b7": "*", "\u2192": "->",
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
        "\u00a0": " ",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text.encode("latin-1", errors="replace").decode("latin-1")


class _ResearchPDF(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(100, 116, 139)
        self.cell(0, 8, "MCP ResearchOS - Research Report", align="R", new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 10, f"Page {self.page_no()} of {{nb}}", align="C")


def generate_research_pdf(session: dict[str, Any]) -> bytes:
    """Render a completed research session into a formatted PDF."""
    pdf = _ResearchPDF()
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    topic = _clean_text(str(session.get("topic", "Research Report")))
    rid = _clean_text(str(session.get("id", "unknown")))
    ts = _clean_text(str(session.get("timestamp", "N/A")))
    state = session.get("state", {})
    plan = state.get("plan", {})
    report = _clean_text(str(state.get("report", "")))
    evidence = state.get("evidence", [])
    agent_logs = state.get("agent_logs", [])

    # Title & Metadata
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(15, 23, 42)
    pdf.multi_cell(pdf.epw, 8, topic, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(pdf.epw, 5, f"Research ID: {rid}   |   Timestamp: {ts}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Methodology & Agent Activity
    if plan.get("methodology") or agent_logs:
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(pdf.epw, 7, "Methodology & Agent Activity", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(30, 41, 59)
        if plan.get("methodology"):
            pdf.multi_cell(pdf.epw, 5, _clean_text(f"Methodology: {plan['methodology']}"), new_x="LMARGIN", new_y="NEXT")
        if agent_logs:
            agents_summary = ", ".join(
                f"{l.get('agent', 'agent')}({l.get('status', 'ok')})" for l in agent_logs[:10]
            )
            pdf.multi_cell(pdf.epw, 5, _clean_text(f"Agents Executed: {agents_summary}"), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

    # Main Report
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(pdf.epw, 7, "Research Report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(30, 41, 59)
    for para in re.split(r"\n{2,}", report or "No report content available."):
        p_str = para.strip()
        if "|" in p_str and p_str.count("\n") >= 1:
            pdf.set_font("Courier", "", 8)
            pdf.multi_cell(pdf.epw, 4.5, p_str, new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 10)
        else:
            pdf.multi_cell(pdf.epw, 5, p_str, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    # Evidence & Citations
    if evidence:
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(pdf.epw, 7, f"Evidence & Source Citations ({len(evidence)})", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(30, 41, 59)
        for idx, ev in enumerate(evidence[:20], start=1):
            src = ev.get("source") or f"{ev.get('server', '')}.{ev.get('tool', '')}"
            meta = ev.get("metadata") or {}
            meta_parts = []
            if meta.get("filename"):
                meta_parts.append(f"file={meta['filename']}")
            if meta.get("page") is not None:
                meta_parts.append(f"page={meta['page']}")
            if meta.get("chunk_id"):
                meta_parts.append(f"chunk={meta['chunk_id']}")
            if meta.get("score") is not None:
                meta_parts.append(f"score={meta['score']}")
            meta_str = f" ({', '.join(meta_parts)})" if meta_parts else ""
            snippet = _clean_text(str(ev.get("output_summary", ""))[:280].replace("\n", " "))
            pdf.multi_cell(pdf.epw, 5, _clean_text(f"{idx}. [{src}]{meta_str}: {snippet}"), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)

    return bytes(pdf.output())
