"""Document processing pipeline.

upload -> recognise type -> extract (template parser / table parser / Claude AI incl. OCR) -> normalise ->
validate -> compare with previous revision -> store as *pending review*.
"""
from __future__ import annotations

import csv
import io
import logging
import re
import shutil
import subprocess
import tempfile
import traceback
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select

from ..compare import compare_cost_lines, compare_items
from ..db import CostLine, Document, Item, Project, SessionLocal, audit, now
from ..disciplines import building_from_text, classify, from_division, normalise
from ..validate import find_duplicates, validate_cost_line, validate_document, validate_item
from . import ai, tender_workbook
from .tables import parse_table

log = logging.getLogger("pipeline")

EXCEL_EXT = {".xlsx", ".xlsm", ".xls", ".csv"}
PDF_EXT = {".pdf"}
WORD_EXT = {".docx", ".doc", ".rtf", ".odt"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".tif", ".tiff", ".bmp"}
ALLOWED_EXT = EXCEL_EXT | PDF_EXT | WORD_EXT | IMAGE_EXT | {".txt"}

ITEM_FIELDS = ("source_ref", "plot", "building", "floor", "discipline", "division", "section", "item_code",
               "description", "unit", "qty", "unit_rate", "amount", "actual_qty", "actual_amount", "material",
               "labour", "equipment", "subcontract", "direct_cost", "manhours", "supplier", "brand")
LINE_FIELDS = ("key", "label", "plot", "building", "discipline", "division", "material", "labour", "equipment",
               "subcontract", "direct_cost", "overhead", "profit", "selling", "manhours", "basis", "source_ref")

RULES = [
    ("quotation", r"quot|quote|offer|proposal|\bRFQ\b"),
    ("client_comments", r"comment|clarif|\bPTC|\bTQ\b|query|queries|RFI"),
    ("contract", r"contract|award|\bLOA\b|letter of (award|acceptance)|agreement|purchase order|\bPO\b"),
    ("programme", r"programme|program\b|schedule|gantt|baseline|primavera|\bP6\b|\bmsp\b"),
    ("manhours", r"man[\s-]?hour|manpower|histogram|labou?r schedule"),
    ("submittal_plan", r"submi(ssion|ttal) plan|material submi"),
    ("price_schedule", r"price list|pricing schedule|rate list|material price"),
    ("cost_estimate", r"estimate|cost breakdown|costing|budget"),
    ("tender_spec", r"spec|specification|tender doc|\bITT\b|scope of work|preferred manufacturer"),
    ("drawing", r"\bdrawing|\bdwg\b|^[A-Z]{1,3}-[A-Z]\d-\d{3}"),
    ("revised_boq", r"revis|addend|\bR\d\b|\brev\b|re-?measure"),
    ("boq", r"\bBOQ\b|bill of quantit|\bbill\b"),
]


def rules_classify(filename: str, text: str = "", has_actual_qty: bool = False) -> tuple[str, float]:
    hay = f"{filename}\n{text[:4000]}"
    if has_actual_qty:
        return "measured_quantities", 0.7
    for t, pat in RULES:
        if re.search(pat, filename, re.I):
            return t, 0.6
    for t, pat in RULES:
        if re.search(pat, hay, re.I):
            return t, 0.4
    return "other", 0.2


def series_key_for(filename: str) -> str:
    stem = Path(filename).stem.lower()
    stem = re.sub(r"\b(r|rev|revision|v|ver)[\s._-]*\d+\b", " ", stem)
    stem = re.sub(r"\b(copy|final|draft|updated|new)\b|\(\d+\)", " ", stem)
    stem = re.sub(r"[^a-z0-9]+", " ", stem).strip()
    return stem or "document"


# ------------------------------------------------------------------ file readers
def _soffice_convert(path: Path, fmt: str) -> Optional[Path]:
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        return None
    out = Path(tempfile.mkdtemp(prefix="conv-"))
    try:
        subprocess.run([exe, "--headless", "--convert-to", fmt, "--outdir", str(out), str(path)],
                       check=True, capture_output=True, timeout=180)
    except Exception:  # noqa: BLE001
        return None
    files = list(out.iterdir())
    return files[0] if files else None


def excel_rows(path: Path) -> dict[str, list[list[Any]]]:
    ext = path.suffix.lower()
    if ext == ".csv":
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
            return {"CSV": [list(r) for r in csv.reader(f)]}
    if ext == ".xls":
        conv = _soffice_convert(path, "xlsx")
        if not conv:
            raise RuntimeError("Legacy .xls needs LibreOffice to convert; save the file as .xlsx and re-upload.")
        path = conv
    import openpyxl
    from .tender_workbook import _slim_xlsx
    wb = openpyxl.load_workbook(_slim_xlsx(str(path)), data_only=True, read_only=True, keep_links=False)
    out = {}
    for ws in wb.worksheets:
        if getattr(ws, "sheet_state", "visible") != "visible":
            continue
        out[ws.title] = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    return out


def rows_to_text(sheets: dict[str, list[list[Any]]], max_chars: int = 400_000, rows_per_sheet: int = 4000) -> str:
    buf = io.StringIO()
    for name, rows in sheets.items():
        buf.write(f"\n### Sheet: {name}\n")
        for i, r in enumerate(rows[:rows_per_sheet], start=1):
            cells = ["" if c is None else str(c).replace("\n", " ") for c in r]
            while cells and not cells[-1]:
                cells.pop()
            if cells:
                buf.write(f"{i}: " + " | ".join(cells) + "\n")
            if buf.tell() > max_chars:
                buf.write("\n[truncated]\n")
                return buf.getvalue()
    return buf.getvalue()


def pdf_text(path: Path) -> tuple[list[str], list[list[list[Any]]]]:
    import pdfplumber
    pages, tables = [], []
    with pdfplumber.open(str(path)) as pdf:
        for p in pdf.pages:
            pages.append(p.extract_text() or "")
            try:
                # drawings hold tens of thousands of vector lines: table detection on them is slow and
                # memory-hungry and finds no BOQ tables
                if len(p.objects.get("line", ())) + len(p.objects.get("curve", ())) > 20000:
                    p.close()
                    continue
                for t in p.extract_tables():
                    tables.append(t)
            except Exception:  # noqa: BLE001
                pass
            p.close()          # free the page's parsed objects (drawings can hold hundreds of MB)
    return pages, tables


def word_content(path: Path) -> tuple[str, list[list[list[Any]]]]:
    if path.suffix.lower() != ".docx":
        conv = _soffice_convert(path, "docx")
        if not conv:
            raise RuntimeError("This Word format needs LibreOffice to convert; save as .docx and re-upload.")
        path = conv
    import docx
    d = docx.Document(str(path))
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    tables = []
    for t in d.tables:
        rows = [[c.text.strip() for c in r.cells] for r in t.rows]
        tables.append(rows)
        parts.append("\n".join(" | ".join(r) for r in rows))
    return "\n".join(parts), tables


# ------------------------------------------------------------------ normalisation
def _clean_num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def normalise_item(it: dict, ctx: dict) -> dict:
    out = {f: it.get(f) for f in ITEM_FIELDS}
    for f in ("qty", "unit_rate", "amount", "actual_qty", "actual_amount", "material", "labour", "equipment",
              "subcontract", "direct_cost", "manhours"):
        out[f] = _clean_num(out.get(f))
    for f in ("source_ref", "plot", "building", "floor", "division", "section", "item_code", "unit", "supplier", "brand"):
        v = out.get(f)
        out[f] = None if v in (None, "") else str(v).strip()[:300]
    desc = str(out.get("description") or "").strip()
    grp = it.get("group") or ""
    if grp and len(desc) < 60 and grp not in desc:
        desc = f"{grp} - {desc}" if desc else grp
    out["description"] = desc
    # building
    b = out.get("building")
    if b:
        out["building"] = building_from_text(b) or b.upper()[:20]
    else:
        out["building"] = ctx.get("building")
    out["plot"] = out.get("plot") or ctx.get("plot")
    # discipline
    d = normalise(out.get("discipline")) if out.get("discipline") else None
    if not d:
        d = classify(out.get("section"), it.get("group"), desc, default=None) or from_division(out.get("division")) \
            or ctx.get("discipline")
    out["discipline"] = d
    if not out.get("supplier") and ctx.get("supplier"):
        out["supplier"] = ctx["supplier"]
    if out.get("direct_cost") is None:
        parts = [out.get(k) for k in ("material", "labour", "equipment", "subcontract")]
        if any(p is not None for p in parts):
            out["direct_cost"] = sum(p or 0 for p in parts)
    return out


def normalise_line(cl: dict, ctx: dict, n: int) -> dict:
    out = {f: cl.get(f) for f in LINE_FIELDS}
    for f in ("material", "labour", "equipment", "subcontract", "direct_cost", "overhead", "profit", "selling", "manhours"):
        out[f] = _clean_num(out.get(f))
    out["key"] = str(out.get("key") or f"L{n + 1}")[:80]
    out["label"] = str(out.get("label") or out["key"])[:300]
    out["discipline"] = normalise(out.get("discipline")) or classify(out["label"], default=None) or ctx.get("discipline")
    b = out.get("building")
    out["building"] = (building_from_text(b) or str(b).upper()[:20]) if b else ctx.get("building")
    out["plot"] = out.get("plot") or ctx.get("plot")
    if out.get("direct_cost") is None:
        parts = [out.get(k) for k in ("material", "labour", "equipment", "subcontract")]
        if any(p is not None for p in parts):
            out["direct_cost"] = sum(p or 0 for p in parts)
    if out.get("selling") is None and all(out.get(k) is not None for k in ("direct_cost", "overhead", "profit")):
        out["selling"] = out["direct_cost"] + out["overhead"] + out["profit"]
    out["basis"] = out.get("basis") or "Extracted from document"
    return out


def merge_ai(parts: list[dict]) -> dict:
    if not parts:
        return {}
    head = {}
    for p in parts:
        for k, v in p.items():
            if k in ("items", "cost_lines", "milestones", "stated_totals", "key_points", "missing_information"):
                head.setdefault(k, [])
                head[k].extend(v or [])
            elif head.get(k) in (None, "") and v not in (None, ""):
                head[k] = v
    return head


# ------------------------------------------------------------------ extraction per format
def extract_excel(path: Path, filename: str, hints: str) -> dict:
    import openpyxl
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        wb = openpyxl.load_workbook(tender_workbook._slim_xlsx(str(path)), read_only=True, keep_links=False)
        names = wb.sheetnames
        wb.close()
        if tender_workbook.is_tender_workbook(names):
            try:
                return tender_workbook.extract(str(path))
            except Exception as e:  # noqa: BLE001 - layout differs; fall back to the generic parser
                log.warning("tender template failed: %s", e)
    sheets = excel_rows(path)
    items: list[dict] = []
    stated: list[dict] = []
    has_actual = False
    for name, rows in sheets.items():
        res = parse_table(rows, ref_prefix=f"{name}!")
        if res["items"]:
            sheet_bldg = building_from_text(name)
            for it in res["items"]:
                if sheet_bldg and not it.get("building"):
                    it["building"] = sheet_bldg
                it.setdefault("discipline", None)
                it["discipline"] = classify(it.get("section"), it.get("group"), it.get("description"), name, default=None)
            items.extend(res["items"])
            stated.extend(res["stated_totals"])
            has_actual = has_actual or "actual_qty" in res["columns"]
    preview = rows_to_text({k: v[:60] for k, v in sheets.items()}, max_chars=30_000)
    header: dict = {}
    method = "Excel table parser (header-mapped columns)"
    doc_type, conf = rules_classify(filename, preview, has_actual)
    if ai.available():
        if items:
            res, err = ai.safe(ai.classify_preview, preview, filename)
            if res:
                header = res
                doc_type, conf = res["doc_type"], res.get("doc_type_confidence") or 0.8
                if has_actual and doc_type in ("boq", "revised_boq"):
                    doc_type = "measured_quantities"
                method += " + Claude document recognition"
            elif err:
                header["ai_error"] = err
        else:
            res, err = ai.safe(ai.extract_from_text, rows_to_text(sheets), filename, hints)
            if res:
                header = res
                items = res.get("items", [])
                stated = res.get("stated_totals", [])
                doc_type, conf = res["doc_type"], res.get("doc_type_confidence") or 0.8
                method = "Claude AI extraction (workbook content)"
                return {"doc_type": doc_type, "confidence": conf, "header": header, "items": items,
                        "cost_lines": res.get("cost_lines", []), "stated_totals": stated, "issues": [],
                        "method": method}
            header["ai_error"] = err
    return {"doc_type": doc_type, "confidence": conf, "header": header, "items": items, "cost_lines": [],
            "stated_totals": stated, "issues": [], "method": method}


def extract_pdf(path: Path, filename: str, hints: str) -> dict:
    pages, tables = pdf_text(path)
    chars = sum(len(p) for p in pages)
    scanned = len(pages) > 0 and chars / max(1, len(pages)) < 80
    if ai.available():
        from pypdf import PdfReader, PdfWriter
        reader = PdfReader(str(path))
        n = len(reader.pages)
        chunk = 20
        parts, errors = [], []
        for start in range(0, n, chunk):
            w = PdfWriter()
            for i in range(start, min(n, start + chunk)):
                w.add_page(reader.pages[i])
            buf = io.BytesIO()
            w.write(buf)
            res, err = ai.safe(ai.extract_from_pdf_bytes, buf.getvalue(), filename, hints, start)
            if res:
                parts.append(res)
            else:
                errors.append(f"pages {start + 1}-{min(n, start + chunk)}: {err}")
        if parts:
            m = merge_ai(parts)
            issues = [{"severity": "error", "code": "ai_partial", "message": f"AI extraction failed for {e}"}
                      for e in errors]
            return {"doc_type": m.get("doc_type", "other"), "confidence": m.get("doc_type_confidence"),
                    "header": m, "items": m.get("items", []), "cost_lines": m.get("cost_lines", []),
                    "stated_totals": m.get("stated_totals", []), "issues": issues,
                    "method": f"Claude AI extraction ({'scanned PDF / OCR' if scanned else 'PDF'}, {n} pages)"}
        if scanned:
            raise RuntimeError("AI extraction failed for this scanned PDF: " + "; ".join(errors))
    if scanned:
        raise RuntimeError("This PDF is scanned (image only). OCR needs the AI service: set ANTHROPIC_API_KEY.")
    items, stated = [], []
    for ti, t in enumerate(tables):
        res = parse_table(t, ref_prefix=f"table{ti + 1}:row")
        items.extend(res["items"])
        stated.extend(res["stated_totals"])
    text = "\n".join(pages)
    doc_type, conf = rules_classify(filename, text)
    return {"doc_type": doc_type, "confidence": conf, "header": {"summary": text[:600]}, "items": items,
            "cost_lines": [], "stated_totals": stated,
            "issues": [{"severity": "info", "code": "no_ai",
                        "message": "AI service not configured: only ruled tables were parsed from this PDF."}],
            "method": "PDF table parser (no AI)"}


def extract_word(path: Path, filename: str, hints: str) -> dict:
    text, tables = word_content(path)
    if ai.available():
        res, err = ai.safe(ai.extract_from_text, text[:600_000], filename, hints)
        if res:
            return {"doc_type": res["doc_type"], "confidence": res.get("doc_type_confidence"), "header": res,
                    "items": res.get("items", []), "cost_lines": res.get("cost_lines", []),
                    "stated_totals": res.get("stated_totals", []), "issues": [],
                    "method": "Claude AI extraction (Word document)"}
        issues = [{"severity": "error", "code": "ai_failed", "message": f"AI extraction failed: {err}"}]
    else:
        issues = [{"severity": "info", "code": "no_ai", "message": "AI service not configured: only tables were parsed."}]
    items, stated = [], []
    for ti, t in enumerate(tables):
        res = parse_table(t, ref_prefix=f"table{ti + 1}:row")
        items.extend(res["items"])
        stated.extend(res["stated_totals"])
    doc_type, conf = rules_classify(filename, text)
    return {"doc_type": doc_type, "confidence": conf, "header": {"summary": text[:600]}, "items": items,
            "cost_lines": [], "stated_totals": stated, "issues": issues, "method": "Word table parser"}


def extract_image(path: Path, filename: str, hints: str) -> dict:
    if not ai.available():
        raise RuntimeError("Image documents need OCR from the AI service: set ANTHROPIC_API_KEY.")
    ext = path.suffix.lower()
    data = path.read_bytes()
    media = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
             ".gif": "image/gif"}.get(ext)
    if media is None:   # tif / bmp -> png
        from PIL import Image
        im = Image.open(path)
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "PNG")
        data, media = buf.getvalue(), "image/png"
    res, err = ai.safe(ai.extract_from_image, data, media, filename, hints)
    if not res:
        raise RuntimeError(f"AI OCR failed: {err}")
    return {"doc_type": res["doc_type"], "confidence": res.get("doc_type_confidence"), "header": res,
            "items": res.get("items", []), "cost_lines": res.get("cost_lines", []),
            "stated_totals": res.get("stated_totals", []), "issues": [], "method": "Claude AI OCR (image)"}


# ------------------------------------------------------------------ orchestration
def process_document(doc_id: int) -> None:
    db = SessionLocal()
    try:
        doc = db.get(Document, doc_id)
        if doc is None:
            return
        project = db.get(Project, doc.project_id)
        doc.status = "processing"
        doc.error = None
        db.commit()
        from .. import storage
        path = storage.ensure(doc.stored_path)
        if path is None:
            raise FileNotFoundError(f"Stored file for document {doc.id} is missing")
        ext = path.suffix.lower()
        buildings = project.buildings or {}
        hints = ("Project buildings: " + "; ".join(f"{k} = {v}" for k, v in buildings.items())) if buildings else ""
        if ext in EXCEL_EXT:
            res = extract_excel(path, doc.filename, hints)
        elif ext in PDF_EXT:
            res = extract_pdf(path, doc.filename, hints)
        elif ext in WORD_EXT:
            res = extract_word(path, doc.filename, hints)
        elif ext in IMAGE_EXT:
            res = extract_image(path, doc.filename, hints)
        elif ext == ".txt":
            text = path.read_text(errors="replace")
            if ai.available():
                r, err = ai.safe(ai.extract_from_text, text, doc.filename, hints)
                if not r:
                    raise RuntimeError(err)
                res = {"doc_type": r["doc_type"], "confidence": r.get("doc_type_confidence"), "header": r,
                       "items": r.get("items", []), "cost_lines": r.get("cost_lines", []),
                       "stated_totals": r.get("stated_totals", []), "issues": [], "method": "Claude AI (text)"}
            else:
                t, c = rules_classify(doc.filename, text)
                res = {"doc_type": t, "confidence": c, "header": {"summary": text[:600]}, "items": [],
                       "cost_lines": [], "stated_totals": [], "issues": [], "method": "text"}
        else:
            raise RuntimeError(f"Unsupported file type {ext}")

        header = res.get("header") or {}
        if doc.doc_type_source != "user":
            doc.doc_type = res.get("doc_type") or "other"
            doc.doc_type_confidence = res.get("confidence")
            doc.doc_type_source = "ai" if "Claude" in (res.get("method") or "") else "rules"
        ctx = {
            "building": building_from_text(header.get("building"), doc.filename) if (header.get("building") or doc.filename) else None,
            "plot": header.get("plot_number"),
            "discipline": normalise(header.get("discipline")) if header.get("discipline") else classify(doc.filename),
            "supplier": header.get("supplier") if doc.doc_type == "quotation" else None,
        }
        items = [normalise_item(it, ctx) for it in res.get("items", [])]
        lines = [normalise_line(cl, ctx, n) for n, cl in enumerate(res.get("cost_lines", []))]
        dups = find_duplicates(items)

        # replace any earlier extraction of this document
        for it in list(doc.items):
            db.delete(it)
        for cl in list(doc.cost_lines):
            db.delete(cl)
        db.flush()
        for n, it in enumerate(items):
            db.add(Item(document_id=doc.id, project_id=doc.project_id, seq=n,
                        issues=validate_item(it) + dups.get(n, []), **it))
        for cl in lines:
            db.add(CostLine(document_id=doc.id, project_id=doc.project_id, issues=validate_cost_line(cl), **cl))

        doc_issues = list(res.get("issues", [])) + validate_document(items, lines, res.get("stated_totals", []))
        for m in header.get("missing_information") or []:
            doc_issues.append({"severity": "review", "code": "missing_info", "message": m})
        if header.get("ai_error"):
            doc_issues.append({"severity": "warning", "code": "ai_failed",
                               "message": f"AI recognition failed ({header['ai_error']}); rules were used."})
        if not ai.available() and res.get("method", "").startswith(("Excel", "PDF", "Word")):
            doc_issues.append({"severity": "info", "code": "no_ai",
                               "message": "AI service not configured; document type identified by rules."})
        doc.issues = doc_issues
        doc.extracted = {k: v for k, v in header.items() if k not in ("items", "cost_lines")}
        doc.extracted["stated_totals"] = res.get("stated_totals", [])
        doc.extraction_method = res.get("method")
        db.flush()

        # comparison with the previous revision
        if doc.previous_id:
            prev = db.get(Document, doc.previous_id)
            if prev is not None:
                prev_items = [_item_dict(i) for i in prev.items]
                new_items = [_item_dict(i) for i in db.scalars(select(Item).where(Item.document_id == doc.id)).all()]
                cmp = compare_items(prev_items, new_items)
                cmp["cost_lines"] = compare_cost_lines([_line_dict(c) for c in prev.cost_lines],
                                                       [_line_dict(c) for c in doc.cost_lines])
                cmp["previous_document_id"] = prev.id
                cmp["previous_revision"] = prev.revision_no
                doc.comparison = cmp
        doc.status = "pending_review"
        doc.processed_at = now()
        audit(db, None, "document.extracted", project_id=doc.project_id, entity="document", entity_id=doc.id,
              detail={"items": len(items), "cost_lines": len(lines), "method": doc.extraction_method,
                      "doc_type": doc.doc_type})
        db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        doc = db.get(Document, doc_id)
        if doc is not None:
            doc.status = "failed"
            doc.error = str(e)[:2000]
            audit(db, None, "document.failed", project_id=doc.project_id, entity="document", entity_id=doc.id,
                  detail={"error": str(e)[:500], "trace": traceback.format_exc()[-1500:]})
            db.commit()
        log.exception("processing failed for document %s", doc_id)
    finally:
        db.close()


def _item_dict(i: Item) -> dict:
    return {c: getattr(i, c) for c in ("id", "source_ref", "building", "discipline", "section", "item_code",
                                       "description", "unit", "qty", "unit_rate", "amount", "direct_cost")}


def _line_dict(c: CostLine) -> dict:
    return {"key": c.key, "label": c.label, "selling": c.selling, "direct_cost": c.direct_cost}
