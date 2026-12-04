"""Render a Markdown report to PDF (fpdf2)."""

import re

from fpdf import FPDF

# fpdf2's core fonts only cover Latin-1; map common Unicode punctuation first.
_REPLACEMENTS = {
    "‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
    "…": "...", "•": "-", " ": " ", "→": "->", "←": "<-", "≤": "<=",
    "≥": ">=", "≈": "~", "✓": "v", "✔": "v", "✗": "x",
}


def _latin1(text: str) -> str:
    for src, dst in _REPLACEMENTS.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", "ignore").decode("latin-1")


def report_title(markdown: str, fallback: str = "Report") -> str:
    """Return the first Markdown heading, or *fallback*."""
    for line in markdown.splitlines():
        if line.lstrip().startswith("#"):
            return line.lstrip("#").strip() or fallback
    return fallback


def report_filename(title: str) -> str:
    """Turn a title into a safe PDF filename."""
    slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:60]
    return f"{slug or 'report'}.pdf"


def markdown_to_pdf(markdown: str) -> bytes:
    """Render simple Markdown (headings, bullets, **bold**) to PDF bytes."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin
    sizes = {1: 18, 2: 14, 3: 12}

    for raw in markdown.splitlines():
        line = _latin1(raw.rstrip())
        if not line.strip():
            pdf.ln(3)
            continue
        heading = re.match(r"^(#{1,3})\s+(.*)", line)
        if heading:
            level = len(heading.group(1))
            pdf.set_font("Helvetica", "B", sizes[level])
            pdf.ln(2)
            pdf.multi_cell(width, sizes[level] * 0.5, heading.group(2).replace("**", ""))
            pdf.ln(1)
            continue
        pdf.set_font("Helvetica", "", 11)
        bullet = re.match(r"^\s*[-*]\s+(.*)", line)
        if bullet:
            line = "  - " + bullet.group(1)
        pdf.multi_cell(width, 6, line, markdown=True)

    return bytes(pdf.output())
