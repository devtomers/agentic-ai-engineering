"""Render a Markdown report to PDF (fpdf2)."""

import re
from pathlib import Path

from fpdf import FPDF

# A Unicode font (Greek, Cyrillic, math symbols …) if the system has DejaVu
# (the Docker image installs fonts-dejavu-core); otherwise Helvetica (Latin-1 only).
_FONT_DIRS = ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/TTF", "/usr/share/fonts/dejavu")


def _dejavu() -> tuple[Path, Path] | None:
    for folder in map(Path, _FONT_DIRS):
        regular, bold = folder / "DejaVuSans.ttf", folder / "DejaVuSans-Bold.ttf"
        if regular.is_file() and bold.is_file():
            return regular, bold
    return None


def _md_escape(text: str) -> str:
    # fpdf2 reads "__" as italics, "--" as underline, "~~" as strikethrough – keep
    # them literal (e.g. __init__, --verbose); only **bold** stays formatting.
    text = text.replace("\\", "\\\\")
    for marker in ("__", "--", "~~"):
        text = text.replace(marker, "\\" + marker)
    return text


# Helvetica only covers Latin-1; map common Unicode punctuation first.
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
    fonts = _dejavu()
    family = "Helvetica"
    if fonts:
        pdf.add_font("DejaVu", "", str(fonts[0]))
        pdf.add_font("DejaVu", "B", str(fonts[1]))
        family = "DejaVu"
    to_text = (lambda t: t) if fonts else _latin1
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin
    sizes = {1: 18, 2: 14, 3: 12}

    for raw in markdown.splitlines():
        line = to_text(raw.rstrip())
        if not line.strip():
            pdf.ln(3)
            continue
        heading = re.match(r"^(#{1,3})\s+(.*)", line)
        if heading:
            level = len(heading.group(1))
            pdf.set_font(family, "B", sizes[level])
            pdf.ln(2)
            pdf.multi_cell(width, sizes[level] * 0.5, heading.group(2).replace("**", ""), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
            continue
        pdf.set_font(family, "", 11)
        bullet = re.match(r"^\s*[-*]\s+(.*)", line)
        if bullet:
            line = "  - " + bullet.group(1)
        pdf.multi_cell(width, 6, _md_escape(line), markdown=True, new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())
