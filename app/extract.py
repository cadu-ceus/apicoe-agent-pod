"""Turn uploaded files into plain text the agents can read."""
from __future__ import annotations

from pathlib import Path

TEXT_EXT = {".txt", ".md", ".yaml", ".yml", ".json", ".xml", ".wsdl", ".xsd", ".csv", ".raml", ".graphql"}


def extract_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in TEXT_EXT:
        return path.read_text(encoding="utf-8", errors="replace")
    if ext == ".docx":
        return _docx(path)
    if ext == ".pdf":
        return _pdf(path)
    if ext in {".xlsx", ".xlsm"}:
        return _xlsx(path)
    raise ValueError(f"Unsupported file type: {ext}. Use Word, PDF, Excel, or text files.")


def _docx(path: Path) -> str:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = docx.Document(str(path))
    out: list[str] = []
    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, d)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name or "") if p.style is not None else ""
            if style.startswith("Heading"):
                level = style.replace("Heading", "").strip() or "1"
                hashes = "#" * int(level) if level.isdigit() else "#"
                out.append(f"\n{hashes} {text}")
            else:
                out.append(text)
        elif tag == "tbl":
            t = Table(child, d)
            for row in t.rows:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                out.append("| " + " | ".join(cells) + " |")
            out.append("")
    return "\n".join(out)


def _pdf(path: Path) -> str:
    from pypdf import PdfReader

    r = PdfReader(str(path))
    return "\n\n".join(f"[Page {i + 1}]\n{p.extract_text() or ''}" for i, p in enumerate(r.pages))


def _xlsx(path: Path) -> str:
    from openpyxl import load_workbook

    wb = load_workbook(str(path), data_only=True, read_only=True)
    out: list[str] = []
    for ws in wb.worksheets:
        out.append(f"## Sheet: {ws.title}")
        for row in ws.iter_rows(values_only=True):
            if any(v is not None for v in row):
                out.append("| " + " | ".join("" if v is None else str(v) for v in row) + " |")
    return "\n".join(out)
