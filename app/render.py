"""Write agent output to Word, Excel and YAML files."""
from __future__ import annotations

from pathlib import Path

from .config import TEMPLATES_DIR


def _new_doc(template_name: str):
    import docx

    base = TEMPLATES_DIR / "docx" / f"{template_name}.docx"
    d = docx.Document(str(base)) if base.exists() else docx.Document()
    return d


def _table(d, columns: list[str], rows: list[list[str]]):
    from docx.shared import Pt

    if not columns:
        return
    t = d.add_table(rows=1, cols=len(columns))
    try:
        t.style = "Table Grid"
    except Exception:
        pass
    for i, c in enumerate(columns):
        cell = t.rows[0].cells[i]
        cell.text = ""
        run = cell.paragraphs[0].add_run(c)
        run.bold = True
    for r in rows:
        cells = t.add_row().cells
        for i in range(len(columns)):
            cells[i].text = r[i] if i < len(r) else ""
    for row in t.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(9)
    d.add_paragraph()


def _style(d, name: str, fallback: str = "Normal") -> str:
    return name if name in [s.name for s in d.styles] else fallback


def write_docx(path: Path, template_name: str, doc: dict, meta: dict,
               assumptions: list[dict], questions: list[dict]) -> None:
    from docx.shared import Pt

    d = _new_doc(template_name)
    d.add_heading(doc["title"], level=0)
    p = d.add_paragraph()
    p.add_run(f"Project: {meta['project']}    Version: {meta['version']}    Generated: {meta['generated']}\n").italic = True
    p.add_run(f"Prepared by: {meta['role']} (AI agent). Draft for human review.").italic = True
    if doc.get("summary"):
        d.add_paragraph(doc["summary"])

    for s in doc["sections"]:
        d.add_heading(s["heading"], level=max(1, min(3, int(s.get("level") or 1))))
        for b in s["blocks"]:
            k = b["kind"]
            if k == "paragraph" and b["text"]:
                d.add_paragraph(b["text"])
            elif k == "bullets":
                for it in b["items"]:
                    d.add_paragraph(it, style=_style(d, "List Bullet"))
            elif k == "numbered":
                for it in b["items"]:
                    d.add_paragraph(it, style=_style(d, "List Number"))
            elif k == "table":
                _table(d, b["columns"], b["rows"])
            elif k == "code" and b["text"]:
                cp = d.add_paragraph()
                run = cp.add_run(b["text"])
                run.font.name = "Consolas"
                run.font.size = Pt(8.5)

    d.add_heading("Assumptions Register", level=1)
    if assumptions:
        d.add_paragraph("These assumptions were made because the information was not provided. "
                        "Please confirm or correct each one.")
        _table(d, ["ID", "Assumption", "Reason", "Impact", "Related question", "Status"],
               [[a["id"], a["assumption"], a["reason"], a["impact"], a.get("related_question", ""), a["status"]]
                for a in assumptions])
    else:
        d.add_paragraph("No assumptions were needed.")

    d.add_heading("Question Log", level=1)
    if questions:
        _table(d, ["ID", "Question", "Answer", "Status"],
               [[q["id"], q["question"], q.get("answer") or "", q["status"]] for q in questions])
    else:
        d.add_paragraph("No questions were raised.")
    d.save(str(path))


def doc_to_text(doc: dict) -> str:
    """Plain-text copy of a document, used as context for downstream agents."""
    out = [f"# {doc['title']}", doc.get("summary", "")]
    for s in doc["sections"]:
        out.append("#" * (int(s.get("level") or 1) + 1) + " " + s["heading"])
        for b in s["blocks"]:
            if b["kind"] in ("paragraph", "code"):
                out.append(b["text"])
            elif b["kind"] in ("bullets", "numbered"):
                out.extend(f"- {i}" for i in b["items"])
            elif b["kind"] == "table":
                out.append("| " + " | ".join(b["columns"]) + " |")
                out.extend("| " + " | ".join(r) + " |" for r in b["rows"])
    return "\n".join(out)


def write_mapping_xlsx(path: Path, tpl: dict, data: dict, assumptions: list[dict]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    hdr_fill = PatternFill("solid", fgColor="1F4E79")
    hdr_font = Font(bold=True, color="FFFFFF")

    def sheet(ws, columns, rows):
        ws.append([c["header"] for c in columns])
        for cell in ws[1]:
            cell.fill, cell.font = hdr_fill, hdr_font
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        for r in rows:
            ws.append([r.get(c["key"], "") for c in columns])
        for i, c in enumerate(columns, start=1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = 24
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "A2"

    ws = wb.active
    ws.title = tpl.get("sheet_name", "API Mapping")[:31]
    sheet(ws, tpl["columns"], data["rows"])
    sheet(wb.create_sheet(tpl.get("field_sheet_name", "Field Mapping")[:31]), tpl["field_columns"], data["field_rows"])
    acols = [{"key": k, "header": h} for k, h in
             [("id", "ID"), ("assumption", "Assumption"), ("reason", "Reason"), ("impact", "Impact"),
              ("related_question", "Related question"), ("status", "Status")]]
    sheet(wb.create_sheet("Assumptions"), acols, assumptions)
    wb.save(str(path))


def mapping_to_text(tpl: dict, data: dict) -> str:
    cols = tpl["columns"]
    out = ["# API Mapping", "| " + " | ".join(c["header"] for c in cols) + " |"]
    out += ["| " + " | ".join(r.get(c["key"], "") for c in cols) + " |" for r in data["rows"]]
    fcols = tpl["field_columns"]
    out += ["", "# Field Mapping", "| " + " | ".join(c["header"] for c in fcols) + " |"]
    out += ["| " + " | ".join(r.get(c["key"], "") for c in fcols) + " |" for r in data["field_rows"]]
    return "\n".join(out)
