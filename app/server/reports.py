"""Excel (openpyxl) and PDF (reportlab) report generation for the current filters."""
from __future__ import annotations

import datetime as dt
import io
from pathlib import Path
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from .calc import Filters, dashboard, gather, quantity_analysis
from .db import DOC_TYPES, Document, Insight, Project

BLUE = "1F4E79"
LIGHT = "DCE6F1"


def _money(v: Optional[float]) -> str:
    return "n/a" if v is None else f"{v:,.0f}"


def _pct(v: Optional[float]) -> str:
    return "n/a" if v is None else f"{v:,.1f}%"


def _filters_text(f: Filters) -> str:
    parts = [f"{k.replace('_', ' ')}: {v}" for k, v in f.__dict__.items() if v]
    return "; ".join(parts) or "None (whole project)"


# ------------------------------------------------------------------ Excel
def _sheet(wb: Workbook, title: str, headers: list[str], rows: list[list[Any]], widths: Optional[list[int]] = None,
           money_cols: tuple[int, ...] = (), pct_cols: tuple[int, ...] = (), total_cols: tuple[int, ...] = ()):
    ws = wb.create_sheet(title[:31])
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=BLUE)
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for r in rows:
        ws.append(r)
    n = len(rows)
    if total_cols and n:
        tr = n + 2
        ws.cell(tr, 1, "TOTAL").font = Font(bold=True)
        for col in total_cols:
            L = get_column_letter(col)
            c = ws.cell(tr, col, f"=SUM({L}2:{L}{n + 1})")
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor=LIGHT)
    for col in money_cols:
        for row in ws.iter_rows(min_row=2, min_col=col, max_col=col):
            for c in row:
                c.number_format = "#,##0.00"
    for col in pct_cols:
        for row in ws.iter_rows(min_row=2, min_col=col, max_col=col):
            for c in row:
                c.number_format = "0.0%"
    for i, w in enumerate(widths or [], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    return ws


def excel_report(db: Session, project: Project, f: Filters) -> bytes:
    d = dashboard(db, project, f)
    k = d["kpis"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = f"{project.name} - Project Cost Report"
    ws["A1"].font = Font(bold=True, size=14, color=BLUE)
    ws["A2"] = f"Generated {dt.datetime.now():%Y-%m-%d %H:%M}. Filters: {_filters_text(f)}. Currency: {project.currency}"
    ws["A3"] = "Figures are from approved, current document revisions only."
    rows = [
        ("Total direct cost", k["direct_cost"]), ("Total overhead", k["overhead"]), ("Total profit", k["profit"]),
        ("Total selling price", k["selling"]), ("Overhead % of direct", (k["overhead_pct"] or 0) / 100 if k["overhead_pct"] is not None else None),
        ("Profit margin % (profit / selling)", (k["profit_margin_pct"] or 0) / 100 if k["profit_margin_pct"] is not None else None),
        ("Material", k["material"]), ("Labour", k["labour"]), ("Equipment", k["equipment"]),
        ("Subcontract", k["subcontract"]), ("Total man-hours", k["manhours"]),
        ("Contractual duration (days)", k["contractual_days"]), ("Estimated required duration (days)", k["estimated_days"]),
        ("Duration variance (days)", k["duration_variance_days"]), ("Documents uploaded", k["documents"]),
        ("Documents approved", k["approved_documents"]), ("Pending reviews", k["pending_reviews"]),
        ("Completion %", k["completion_pct"]), ("Budget", k["budget"]),
    ]
    for i, (label, v) in enumerate(rows, start=5):
        ws.cell(i, 1, label).font = Font(bold=True)
        c = ws.cell(i, 2, v if v is not None else "Not available - for review")
        if isinstance(v, float) and "%" in label:
            c.number_format = "0.0%"
        elif isinstance(v, (int, float)):
            c.number_format = "#,##0.00"
    r = len(rows) + 7
    ws.cell(r, 1, "Data flags for review").font = Font(bold=True, color="C00000")
    for j, fl in enumerate(d["flags"], start=r + 1):
        ws.cell(j, 1, fl)
    ws.column_dimensions["A"].width = 42
    ws.column_dimensions["B"].width = 24

    money = ["Material", "Labour", "Equipment", "Subcontract", "Direct cost", "Overhead", "Profit", "Selling", "Man-hours"]
    def grp_rows(rows, key):
        out = []
        for g in rows:
            if not (g["selling"] or g["direct_cost"] or g["item_count"]):
                continue
            out.append([g[key], g["material"], g["labour"], g["equipment"], g["subcontract"], g["direct_cost"],
                        g["overhead"], g["profit"], g["selling"], g["manhours"], g["item_count"], g["boq_qty"]])
        n = len(out)
        for i, row in enumerate(out, start=2):
            row.append(f"=IFERROR(G{i}/F{i},\"\")")      # overhead %
            row.append(f"=IFERROR(H{i}/I{i},\"\")")      # profit margin %
        return out
    hdr = lambda key: [key] + money + ["BOQ lines", "Total BOQ qty (mixed units)", "Overhead %", "Profit margin %"]  # noqa: E731
    for title, key, rows_ in (("Disciplines", "discipline", d["by_discipline"]), ("Buildings", "building", d["by_building"]),
                              ("Plots", "plot", d["by_plot"]), ("Divisions", "division", d["by_division"])):
        _sheet(wb, title, hdr(key.title()), grp_rows(rows_, key), [34] + [16] * 13,
               money_cols=tuple(range(2, 13)), pct_cols=(13, 14), total_cols=tuple(range(2, 12)))

    lines, items, _, docs = gather(db, project)
    fl = [l for l in lines if f.match(l)]
    _sheet(wb, "Cost lines", ["Document", "Key", "Label", "Plot", "Building", "Discipline", "Division", "Material",
                              "Labour", "Equipment", "Subcontract", "Direct", "Overhead", "Profit", "Selling",
                              "Man-hours", "Basis"],
           [[l["document"], l["key"], l["label"], l["plot"], l["building"], l["discipline"], l["division"],
             l["material"], l["labour"], l["equipment"], l["subcontract"], l["direct_cost"], l["overhead"],
             l["profit"], l["selling"], l["manhours"], l["basis"]] for l in fl],
           [26, 14, 34, 8, 10, 20, 26] + [14] * 9 + [50], money_cols=tuple(range(8, 17)), total_cols=tuple(range(8, 17)))
    fi = [i for i in items if f.match(i)]
    _sheet(wb, "BOQ items", ["Document", "Ref", "Plot", "Building", "Floor", "Discipline", "Division", "Section",
                             "Code", "Description", "Unit", "Qty", "Unit rate", "Amount", "Direct cost",
                             "Actual qty", "Man-hours", "Supplier", "Brand"],
           [[i["document"], i["source_ref"], i["plot"], i["building"], i["floor"], i["discipline"], i["division"],
             i["section"], i["item_code"], i["description"], i["unit"], i["qty"], i["unit_rate"], i["amount"],
             i["direct_cost"], i["actual_qty"], i["manhours"], i["supplier"], i["brand"]] for i in fi],
           [24, 16, 8, 10, 10, 18, 24, 24, 10, 70, 8, 12, 12, 14, 14, 12, 10, 18, 16],
           money_cols=(12, 13, 14, 15, 16, 17), total_cols=(14, 15))
    qa = quantity_analysis(db, project, f)
    _sheet(wb, "Quantity variance", ["Document", "Ref", "Building", "Discipline", "Description", "Unit", "BOQ qty",
                                     "Actual qty", "Variance", "Rate used", "Rate source", "Cost impact"],
           [[r["document"], r["source_ref"], r["building"], r["discipline"], r["description"], r["unit"], r["qty"],
             r["actual_qty"], r["qty_variance"], r["rate_used"], r["rate_source"], r["cost_impact"]] for r in qa["rows"]],
           [24, 16, 10, 18, 70, 8, 12, 12, 12, 12, 30, 14], money_cols=(7, 8, 9, 10, 12), total_cols=(12,))
    p = d["programme"]
    _sheet(wb, "Programme", ["Milestone", "Discipline", "Planned", "Actual", "Variance (days)", "Critical", "Source"],
           [[m["name"], m["discipline"], m["planned_date"], m["actual_date"], m["variance_days"], m["critical"],
             m["source_ref"]] for m in p["milestones"]], [40, 18, 12, 12, 14, 10, 30])
    _sheet(wb, "Manpower", ["Discipline", "Man-hours", "Average headcount"],
           [[m["discipline"], m["manhours"], m["avg_headcount"]] for m in p["manpower"]], [30, 16, 18],
           money_cols=(2, 3), total_cols=(2,))
    ins = db.scalars(select(Insight).where(Insight.project_id == project.id).order_by(Insight.id)).all()
    _sheet(wb, "Insights", ["Source", "Category", "Severity", "Status", "Title", "Detail", "Recommendation",
                            "Cost impact", "References"],
           [[i.source, i.category, i.severity, i.status, i.title, i.detail, i.recommendation, i.cost_impact,
             "; ".join(r.get("text") or "" for r in (i.references or [])[:8])] for i in ins],
           [8, 18, 9, 10, 50, 70, 50, 14, 60], money_cols=(8,))
    all_docs = db.scalars(select(Document).where(Document.project_id == project.id).order_by(Document.id)).all()
    _sheet(wb, "Documents", ["ID", "Title", "File", "Type", "Revision", "Status", "Uploaded", "Method", "Items"],
           [[x.id, x.title, x.filename, DOC_TYPES.get(x.doc_type, x.doc_type), x.revision_no, x.status,
             x.uploaded_at, x.extraction_method, len(x.items)] for x in all_docs], [6, 40, 40, 30, 8, 14, 18, 40, 8])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ PDF
def pdf_report(db: Session, project: Project, f: Filters) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                    TableStyle)

    d = dashboard(db, project, f)
    k = d["kpis"]
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], textColor=colors.HexColor("#1F4E79"), fontSize=16)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=colors.HexColor("#1F4E79"), fontSize=12, spaceBefore=8)
    small = ParagraphStyle("s", parent=ss["Normal"], fontSize=7.5, leading=9)
    body = ParagraphStyle("b", parent=ss["Normal"], fontSize=8.5, leading=11)

    def table(data, widths=None, zebra=True):
        t = Table(data, colWidths=widths, repeatRows=1)
        st = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
              ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 7.5),
              ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#B0B7C3")),
              ("ALIGN", (1, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
        if zebra:
            for i in range(1, len(data)):
                if i % 2 == 0:
                    st.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#F2F5F9")))
        t.setStyle(TableStyle(st))
        return t

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title=f"{project.name} cost report")

    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#6B7280"))
        canvas.drawString(12 * mm, 7 * mm, f"{project.name} - Project Cost Report - generated {dt.datetime.now():%Y-%m-%d %H:%M}")
        canvas.drawRightString(landscape(A4)[0] - 12 * mm, 7 * mm, f"Page {_doc.page}")
        canvas.restoreState()

    story: list[Any] = []
    head = [Paragraph(f"{project.name}", h1),
            Paragraph(f"Project Cost Report &middot; {project.client or ''} &middot; {project.location or ''}", body),
            Paragraph(f"Filters: {_filters_text(f)} &middot; Currency: {project.currency} &middot; "
                      f"Approved current revisions only", small)]
    logo = Path(project.logo_path) if project.logo_path else None
    if logo and logo.exists():
        story.append(Table([[Image(str(logo), width=28 * mm, height=28 * mm, kind="proportional"), head]],
                           colWidths=[34 * mm, None], style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    else:
        story.extend(head)
    story.append(Spacer(1, 4 * mm))
    kp = [["Direct cost", "Overhead", "Profit", "Selling price", "Profit margin", "Man-hours",
           "Contractual days", "Estimated days", "Variance (days)", "Docs / pending"],
          [_money(k["direct_cost"]), _money(k["overhead"]), _money(k["profit"]), _money(k["selling"]),
           _pct(k["profit_margin_pct"]), _money(k["manhours"]), str(k["contractual_days"] or "n/a"),
           _money(k["estimated_days"]), _money(k["duration_variance_days"]),
           f"{k['documents']} / {k['pending_reviews']}"]]
    story.append(table(kp, zebra=False))
    story.append(Paragraph("Cost breakdown by discipline", h2))
    rows = [["Discipline", "Material", "Labour", "Equipment", "Subcontract", "Direct", "Overhead", "OH %",
             "Profit", "Margin %", "Selling", "Man-hours"]]
    for g in d["by_discipline"]:
        rows.append([g["discipline"], _money(g["material"]), _money(g["labour"]), _money(g["equipment"]),
                     _money(g["subcontract"]), _money(g["direct_cost"]), _money(g["overhead"]), _pct(g["overhead_pct"]),
                     _money(g["profit"]), _pct(g["profit_margin_pct"]), _money(g["selling"]), _money(g["manhours"])])
    rows.append(["TOTAL", _money(k["material"]), _money(k["labour"]), _money(k["equipment"]), _money(k["subcontract"]),
                 _money(k["direct_cost"]), _money(k["overhead"]), _pct(k["overhead_pct"]), _money(k["profit"]),
                 _pct(k["profit_margin_pct"]), _money(k["selling"]), _money(k["manhours"])])
    t = table(rows)
    t.setStyle(TableStyle([("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                           ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#DCE6F1"))]))
    story.append(t)
    story.append(Paragraph("Cost by building / area", h2))
    names = d["building_names"]
    rows = [["Building", "Name", "Direct", "Overhead", "Profit", "Selling", "Share", "Man-hours", "BOQ lines"]]
    for g in d["by_building"]:
        if not (g["selling"] or g["item_count"]):
            continue
        rows.append([g["building"], Paragraph(names.get(g["building"], ""), small), _money(g["direct_cost"]),
                     _money(g["overhead"]), _money(g["profit"]), _money(g["selling"]), _pct(g["share_pct"]),
                     _money(g["manhours"]), str(g["item_count"])])
    story.append(table(rows, widths=[22 * mm, 60 * mm] + [None] * 7))
    p = d["programme"]
    story.append(Paragraph("Programme", h2))
    story.append(Paragraph(
        f"Contractual duration: <b>{p['contractual_days'] or 'n/a'} days</b> ({p['contractual_source'] or 'source n/a'}"
        f"{', verified' if p['contractual_verified'] else ', not yet verified against a contract document'}). "
        f"Estimated required: <b>{_money(p['estimated_days'])} days</b> ({p['estimated_source'] or 'n/a'}). "
        f"Variance: <b>{_money(p['variance_days'])} days</b>. Planned start {p['planned_start'] or 'n/a'}, "
        f"finish {p['planned_finish'] or 'n/a'}; actual start {p['actual_start'] or 'n/a'}.", body))
    if p["milestones"]:
        rows = [["Milestone", "Planned", "Actual", "Variance (days)", "Critical"]]
        for m in p["milestones"][:40]:
            rows.append([Paragraph(m["name"], small), str(m["planned_date"] or ""), str(m["actual_date"] or ""),
                         str(m["variance_days"] if m["variance_days"] is not None else ""), "Yes" if m["critical"] else ""])
        story.append(table(rows, widths=[110 * mm, None, None, None, None]))
    if d["flags"]:
        story.append(Paragraph("Data flagged for review", h2))
        for fl in d["flags"]:
            story.append(Paragraph(f"&bull; {fl}", small))
    ins = db.scalars(select(Insight).where(Insight.project_id == project.id, Insight.status != "dismissed")
                     .order_by(Insight.id)).all()
    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    ins = sorted(ins, key=lambda i: order.get(i.severity, 9))[:30]
    if ins:
        story.append(PageBreak())
        story.append(Paragraph("Insights for review (recommendations only; no values changed)", h2))
        rows = [["Severity", "Category", "Finding", "Recommendation", "Impact"]]
        for i in ins:
            rows.append([i.severity, i.category.replace("_", " "), Paragraph(f"<b>{i.title}</b><br/>{i.detail[:400]}", small),
                         Paragraph(i.recommendation or "", small), _money(i.cost_impact)])
        story.append(table(rows, widths=[16 * mm, 26 * mm, 120 * mm, 80 * mm, 22 * mm]))
    docs = db.scalars(select(Document).where(Document.project_id == project.id).order_by(Document.id)).all()
    story.append(Paragraph("Documents", h2))
    rows = [["ID", "Title", "Type", "Rev", "Status", "Lines"]]
    for x in docs:
        rows.append([str(x.id), Paragraph(x.title, small), DOC_TYPES.get(x.doc_type, x.doc_type), str(x.revision_no),
                     x.status, str(len(x.items))])
    story.append(KeepTogether(table(rows, widths=[10 * mm, 120 * mm, 70 * mm, 12 * mm, 26 * mm, 16 * mm])))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
