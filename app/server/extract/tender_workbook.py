"""Recogniser for the priced tender workbook format (CostBreakdown + BILL SUMMARY + priced bill sheets).

It reuses the tailored parser in ``scripts/extract_data.py`` (written for this workbook layout) and maps its
output onto the database model: item lines per bill, and cost lines per bill with the direct / indirect /
profit / selling build-up and the labour / material / equipment / subcontract split.
"""
from __future__ import annotations

import importlib
import re
import sys
from collections import defaultdict
from typing import Any

from ..config import REPO_ROOT
from ..disciplines import classify

REQUIRED_SHEETS = {"CostBreakdown", "BILL SUMMARY"}


def is_tender_workbook(sheetnames: list[str]) -> bool:
    return REQUIRED_SHEETS.issubset(set(sheetnames))


def _extractor():
    scripts = str(REPO_ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    mod = importlib.import_module("extract_data")
    mod.FLAGS.clear()
    return mod


BASE_DISCIPLINE = {
    "General Requirements": "Other Disciplines",
    "Equipment & Conveying": "Other Disciplines",
    "Civil & Structural": "Civil & Structural",
    "Architectural": "Architectural",
    "Electrical": "Electrical",
    "Mechanical": "Mechanical / HVAC",
}


def item_discipline(bill_key: str, base: str, section: str, group: str, desc: str) -> str:
    if bill_key == "DIV02":
        return "External Works"
    if bill_key.startswith("M-"):
        sec = section or group or ""
        d = classify(sec, default=None)
        if d in ("Plumbing & Drainage", "Firefighting", "Mechanical / HVAC"):
            return d
        return classify(group, desc, default="Mechanical / HVAC") if classify(group, desc) in (
            "Plumbing & Drainage", "Firefighting", "Mechanical / HVAC") else "Mechanical / HVAC"
    if bill_key.startswith("E-"):
        d = classify(section, default=None)
        if d == "ELV":
            return "ELV"
        return "Electrical"
    return BASE_DISCIPLINE.get(base, "Other Disciplines")


def months_to_days(text: str | None) -> float | None:
    if not text:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(month|week|day)", str(text), re.I)
    if not m:
        return None
    n = float(m.group(1))
    unit = m.group(2).lower()
    return round(n * (365 / 12), 1) if unit == "month" else n * 7 if unit == "week" else n


class _Cell:
    __slots__ = ("value",)

    def __init__(self, value: Any):
        self.value = value


class _LiteSheet:
    """The parts of the openpyxl worksheet API the extractor uses, backed by plain value rows."""

    def __init__(self, title: str, rows: list[tuple]):
        self.title = title
        self._rows = rows
        self._width = max((len(r) for r in rows), default=0)

    def __getitem__(self, ref: str) -> _Cell:
        from openpyxl.utils.cell import coordinate_from_string, column_index_from_string
        col, row = coordinate_from_string(ref)
        c = column_index_from_string(col) - 1
        r = self._rows[row - 1] if 0 < row <= len(self._rows) else ()
        return _Cell(r[c] if c < len(r) else None)

    def iter_rows(self, min_row: int = 1, max_row: int | None = None, values_only: bool = True):
        w = self._width        # openpyxl yields every row at the sheet's full width
        for r in self._rows[min_row - 1:max_row]:
            yield r + (None,) * (w - len(r)) if len(r) < w else r


def _slim_xlsx(path: str):
    """In-memory copy of the workbook without defined names, external links and the calc chain. The tender
    workbook carries ~9 MB of defined names that openpyxl would otherwise parse into ~200 MB of objects;
    none of them affect cell values."""
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
        for info in src.infolist():
            if info.filename.startswith("xl/externalLinks/") or info.filename == "xl/calcChain.xml":
                continue
            data = src.read(info)
            if info.filename == "xl/workbook.xml":
                data = re.sub(rb"<definedNames>.*?</definedNames>", b"", data, flags=re.S)
                data = re.sub(rb"<externalReferences>.*?</externalReferences>", b"", data, flags=re.S)
            out.writestr(info, data)
    buf.seek(0)
    return buf


class _LiteWorkbook:
    """Read-only workbook held as values only. The tender workbook is ~18 MB; loading it with full cell
    objects takes ~1.4 GB of memory, this takes a fraction of that (fits small hosting plans)."""

    def __init__(self, path: str):
        import openpyxl
        self._wb = openpyxl.load_workbook(_slim_xlsx(path), data_only=True, read_only=True, keep_links=False)
        self._sheets: dict[str, _LiteSheet] = {}
        self.sheetnames = list(self._wb.sheetnames)

    def __getitem__(self, name: str) -> _LiteSheet:
        if name not in self._sheets:          # sheets are read on first use; unused sheets are never loaded
            rows = []
            for r in self._wb[name].iter_rows(values_only=True):
                end = len(r)
                while end and r[end - 1] is None:
                    end -= 1
                rows.append(tuple(r[:end]))
            while rows and not rows[-1]:
                rows.pop()
            self._sheets[name] = _LiteSheet(name, rows)
        return self._sheets[name]

    @property
    def worksheets(self) -> list[_LiteSheet]:
        return [self[n] for n in self.sheetnames]

    def __contains__(self, name: str) -> bool:
        return name in self.sheetnames

    def close(self) -> None:
        self._wb.close()


def extract(path: str) -> dict[str, Any]:
    ex = _extractor()
    wb = _LiteWorkbook(str(path))
    try:
        return _extract(ex, wb)
    finally:
        wb.close()


def _extract(ex, wb) -> dict[str, Any]:
    cb = ex.read_cost_breakdown(wb)
    items_raw, tad_unmatched = ex.parse_bills(wb)
    try:
        tags = ex.price_tags(wb)
    except Exception:  # noqa: BLE001 - optional sheet
        tags = []
    try:
        notes = ex.general_notes(wb)
    except Exception:  # noqa: BLE001
        notes = []

    issues: list[dict] = []
    items: list[dict] = []
    for it in items_raw:
        disc = item_discipline(it["bill"], it["discipline"], it.get("section") or "", it.get("group") or "",
                               it.get("description") or "")
        b = it.get("building")
        items.append({
            "source_ref": f"{it['sheet']}!{it['row']}",
            "building": None if b in ("GEN", None) else b,
            "floor": it.get("floor"),
            "discipline": disc,
            "division": it["billLabel"],
            "section": it.get("section") or None,
            "item_code": it.get("code") or None,
            "description": it.get("fullDescription") or it.get("description") or "",
            "unit": it.get("unit"),
            "qty": it.get("qty"),
            "unit_rate": it.get("rate"),
            "amount": it.get("amount"),
            # tender-adjustment sheets give the change (+/-) in qty and amount; store the adjusted totals
            "actual_qty": (it.get("qty") or 0) + it["tadQty"] if it.get("tadQty") is not None else None,
            "actual_amount": (it.get("amount") or 0) + it["tadAmount"] if it.get("tadAmount") is not None else None,
            "direct_cost": it.get("direct"),
            "_bill": it["bill"],
        })
    for t in tad_unmatched:
        # adjustment lines with no matching BOQ line: new items added by the tender adjustment
        disc = item_discipline(t["bill"], t["discipline"], t.get("section") or "", t.get("group") or "",
                               t.get("description") or "")
        b = t.get("building")
        items.append({
            "source_ref": f"{t.get('sheet')}!{t.get('row')}",
            "building": None if b in ("GEN", None) else b,
            "floor": t.get("floor"), "discipline": disc, "division": t["billLabel"],
            "section": t.get("section") or None, "item_code": t.get("code") or None,
            "description": "[Tender adjustment] " + (t.get("fullDescription") or t.get("description") or ""),
            "unit": t.get("unit"), "qty": 0.0, "unit_rate": t.get("rate"), "amount": None,
            "actual_qty": t.get("qty"), "actual_amount": t.get("amount"), "direct_cost": None,
            "_bill": t["bill"],
        })
    if tad_unmatched:
        issues.append({"severity": "review", "code": "tad_unmatched",
                       "message": f"{len(tad_unmatched)} tender-adjustment lines did not match a BOQ line and were "
                                  f"added as adjustment-only lines (BOQ qty 0).", "ref": None})

    split = cb["summary"].get("costSplitColumns", {})
    # direct cost per bill per sub-discipline, for allocating mixed bills
    share: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for it in items:
        share[it["_bill"]][it["discipline"]] += abs(it.get("direct_cost") or it.get("amount") or 0)

    lines: list[dict] = []
    for b in cb["bills"]:
        key = b["key"]
        base = item_discipline(key, b["discipline"], "", "", "")
        parts = share.get(key) or {}
        total = sum(parts.values())
        if key.startswith(("M-", "E-")) and total > 0 and len(parts) > 1:
            alloc = {d: v / total for d, v in parts.items()}
            basis = ("CostBreakdown bill line split across sub-disciplines in proportion to the direct cost of "
                     "the priced BOQ items in each section")
        else:
            only = next(iter(parts)) if len(parts) == 1 else None
            alloc = {(only if only and key.startswith(("M-", "E-")) else base): 1.0}
            basis = "CostBreakdown bill line"
        sp = split.get(key, {})
        for disc, f in alloc.items():
            def part(v):
                return None if v is None else round(v * f, 2)
            lines.append({
                "key": key if f == 1.0 else f"{key}:{disc}",
                "label": b["label"] if f == 1.0 else f"{b['label']} - {disc}",
                "building": b.get("building"),
                "discipline": disc,
                "division": b["label"],
                "material": part(sp.get("material")),
                "labour": part(sp.get("labour")),
                "equipment": part(sp.get("equipment")),
                "subcontract": part(sp.get("subcontract")),
                "direct_cost": part(b.get("direct")),
                "overhead": part(b.get("indirect")),
                "profit": part(b.get("profit")),
                "selling": part(b.get("selling")),
                "manhours": part(b.get("manhours")),
                "basis": basis if f != 1.0 else basis,
                "source_ref": f"CostBreakdown ({b.get('sourceLabel') or b['label']})",
            })
        if b.get("manhours") in (None, 0) and b.get("direct"):
            issues.append({"severity": "review", "code": "missing_manhours",
                           "message": f"Man-hours not given for {b['label']} in the CostBreakdown sheet.",
                           "ref": "CostBreakdown"})
        sel = sum((it.get("amount") or 0) for it in items if it["_bill"] == key)
        if b.get("selling") and abs(sel - b["selling"]) > max(5000, 0.01 * b["selling"]):
            issues.append({"severity": "review", "code": "reconciliation",
                           "message": f"{b['label']}: priced BOQ items total SAR {sel:,.0f} but the CostBreakdown "
                                      f"selling price is SAR {b['selling']:,.0f}. Lump-sum or collection-page "
                                      f"items may not be itemised.", "ref": "CostBreakdown"})
    for it in items:
        it.pop("_bill", None)

    s = cb["summary"]
    rates = cb.get("rates", {})
    any_rate = next(iter(rates.values()), {}) if rates else {}
    est_days = months_to_days(s.get("projectDuration"))
    header = {
        "project_name": None,
        "duration_text": s.get("projectDuration"),
        "duration_days": est_days,
        "duration_note": ("Converted from months at 365/12 days per month" if est_days and "month" in
                          str(s.get("projectDuration")).lower() else None),
        "start_date_text": s.get("anticipatedStart"),
        "contract_type": s.get("contractType"),
        "built_up_area": s.get("builtUpArea"),
        "number_of_floors": s.get("numberOfFloors"),
        "total_manhours": s.get("totalManhours"),
        "average_labour_rate": s.get("averageLabourRate"),
        "overhead_pct": round(any_rate.get("indirectTotal") * 100, 2) if any_rate.get("indirectTotal") else None,
        "profit_pct": round(any_rate.get("profit") * 100, 2) if any_rate.get("profit") else None,
        "grand_total": s.get("grandTotal"),
        "price_tags": [t.get("text") for t in tags][:40],
        "general_notes": [n.get("text") for n in notes][:40],
        "milestones": [],
    }
    for f in ex.FLAGS:
        issues.append({"severity": f.get("severity", "review"), "code": "source_flag",
                       "message": f"{f.get('area')}: {f.get('item')} - {f.get('detail')}", "ref": None})
    issues.append({"severity": "review", "code": "duration_basis",
                   "message": f"Workbook states project duration '{s.get('projectDuration')}' "
                              f"(about {est_days or '?'} days). Compare with the contractual duration.",
                   "ref": "CostBreakdown!PROJECT DURATION"})
    if str(s.get("anticipatedStart") or "").upper() in ("TBC", "", "NONE"):
        issues.append({"severity": "review", "code": "missing_start",
                       "message": "Anticipated start date is 'TBC' in the workbook.", "ref": "CostBreakdown"})
    return {"doc_type": "tender_workbook", "confidence": 0.95, "stated_totals": [], "header": header, "items": items, "cost_lines": lines,
            "issues": issues, "method": "Tender workbook template parser (CostBreakdown + priced bills + TAD sheets)"}
