"""Turn a saved summary (Markdown) into a downloadable file: plain text or Word (.docx).

The summary's layout comes from templates/summary/summary.md, so this only has to understand the few
Markdown pieces that template uses: headings (#, ##, ###), bullets (- ), **bold**, _italic_, and links.
"""

import io
import re

from docx import Document  # the python-docx package

_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![\w*])[_*](?![_*\s])(.+?)(?<![\s_*])[_*](?![\w*])")


def _plain_inline(text: str) -> str:
    text = _LINK.sub(lambda m: m.group(1) if m.group(1) == m.group(2) else f"{m.group(1)} ({m.group(2)})", text)
    return _ITALIC.sub(r"\1", _BOLD.sub(r"\1", text))


def _lines(markdown: str):
    """(kind, level, text) for each non-empty line; kind is 'heading', 'bullet', or 'text'."""
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)", line)
        if heading:
            yield "heading", len(heading.group(1)), heading.group(2)
        elif re.match(r"^\s*[-*]\s+", line):
            yield "bullet", (len(line) - len(line.lstrip())) // 2, re.sub(r"^\s*[-*]\s+", "", line)
        else:
            yield "text", 0, line.strip()


def to_text(markdown: str) -> str:
    out = []
    for kind, level, text in _lines(markdown):
        text = _plain_inline(text)
        if kind == "heading":
            out += ["", text.upper() if level <= 2 else text, ""]
        elif kind == "bullet":
            out.append("  " * level + "• " + text)
        else:
            out.append(text)
    return "\n".join(out).strip() + "\n"


def _add_runs(paragraph, text: str) -> None:
    """Add text to a Word paragraph, keeping **bold** parts bold."""
    text = _ITALIC.sub(r"\1", _LINK.sub(lambda m: f"{m.group(1)} ({m.group(2)})", text))
    for i, part in enumerate(_BOLD.split(text)):
        if part:
            paragraph.add_run(part).bold = i % 2 == 1  # split() puts the bold parts at odd positions


def to_docx(markdown: str) -> bytes:
    doc = Document()
    for kind, level, text in _lines(markdown):
        if kind == "heading":
            _add_runs(doc.add_heading(level=min(level, 3)), text)
        elif kind == "bullet":
            _add_runs(doc.add_paragraph(style="List Bullet 2" if level else "List Bullet"), text)
        else:
            _add_runs(doc.add_paragraph(), text)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
