#!/usr/bin/env python3
"""Extract dashboard data from the project source documents.

Reads the tender workbooks, submission plans and the preferred manufacturers list
from ``source-data/`` and writes ``public/data/dashboard-data.json``.  Every figure
shown in the dashboard is either read here from a source file or computed in the
browser from the item-level rows written here.  Nothing is estimated: when a value
is not present in the sources it is written as ``null`` and listed in ``dataFlags``
so the dashboard can show it as "Data unavailable - for review".

Usage:  python3 scripts/extract_data.py [--src source-data] [--out public/data/dashboard-data.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from manual_inputs import (  # noqa: E402  (transcribed inputs that cannot be parsed automatically)
    DRAWING_AREAS,
    ELECTRICAL_PLAN,
    BRAND_MAP,
    BRAND_ALIASES,
    CHINESE_ORIGIN_BRANDS,
    VALUE_ENGINEERING,
    SPECIFIED_DURATION_DAYS,
)

BILL_FILE = "x.Bill AQUAT makkah - Copy.xlsx"
MECH_PLAN_FILE = "Mechanical Material Submission Plan - AQUAT MECH.xlsx"
BRANDS_FILE = "AQUAT Makkah_LIST OF PREFERRED MANUFACTURERS SUPPLIERS-2132.doc"

BUILDINGS = {
    "B01": "Main (Factory) Building",
    "B02": "Admin Building",
    "B03": "Refrigeration Building",
    "B04": "Electrical Building",
    "B05": "Utility Building",
    "B06": "Security Building",
    "B07": "Guard Room",
    "SITE": "Site Works",
    "MULTI": "Multiple buildings (combined item)",
    "GEN": "General / not allocated",
}

# Discipline grouping used across the dashboard.
DIV_DISCIPLINE = {
    "1": "General Requirements",
    "2": "Civil & Structural", "3": "Civil & Structural", "4": "Civil & Structural",
    "5": "Civil & Structural", "13": "Civil & Structural",
    "7": "Architectural", "8": "Architectural", "9": "Architectural", "10": "Architectural",
    "11": "Equipment & Conveying", "14": "Equipment & Conveying",
}

# Priced bill sheets -> metadata.  ``tad`` is the matching Tender Adjustment sheet.
BILL_SHEETS = [
    # sheet, bill key, division/label, discipline, building, tad sheet
    ("Div 2", "DIV02", "Div 2 - Site Development", "Civil & Structural", None, None),
    ("Div 3", "DIV03", "Div 3 - Concrete", "Civil & Structural", None, "Tender Adjsutment Div 3"),
    ("Div 4", "DIV04", "Div 4 - Masonry", "Civil & Structural", None, None),
    ("Div 5", "DIV05", "Div 5 - Metal Works", "Civil & Structural", None, None),
    ("Div 7", "DIV07", "Div 7 - Thermal & Moisture Protection", "Architectural", None, "Tender Adjustment Div 7"),
    ("Div 8", "DIV08", "Div 8 - Doors & Windows", "Architectural", None, " Tender Adjustments Div 8"),
    ("Div 9", "DIV09", "Div 9 - Finishes", "Architectural", None, "Tender Adjustment Div 9 "),
    ("DIV 10", "DIV10", "Div 10 - Specialties", "Architectural", None, None),
    ("DIV 11", "DIV11", "Div 11 - Equipment", "Equipment & Conveying", None, None),
    ("Div 13", "DIV13", "Div 13 - Special Construction", "Civil & Structural", None, None),
    ("Div 14", "DIV14", "Div 14 - Conveying Systems", "Equipment & Conveying", None, None),
    ("E-BUILDING-01", "E-B01", "Electrical - Main Building", "Electrical", "B01", "E-TAD-B01"),
    ("E-BUILDING-02", "E-B02", "Electrical - Admin Building", "Electrical", "B02", "E-TAD-B02"),
    ("E-BUILDING-03", "E-B03", "Electrical - Refrigeration Building", "Electrical", "B03", "E-TAD-B03"),
    ("E-BUILDING-04", "E-B04", "Electrical - Electrical Building", "Electrical", "B04", "E-TAD-B04"),
    ("E-BUILDING-05", "E-B05", "Electrical - Utility Building", "Electrical", "B05", "E-TAD-B05"),
    ("BUILDING-06", "E-B06", "Electrical - Security Building", "Electrical", "B06", "E-TAD-B06"),
    ("BUILDING-07", "E-B07", "Electrical - Guard Room", "Electrical", "B07", "E-TAD-B07"),
    ("E-SITE PLAN", "E-SITE", "Electrical - Site", "Electrical", "SITE", "E-TAD-SITE PLAN"),
    ("M- Main Building", "M-B01", "Mechanical - Main Building", "Mechanical", "B01", "M- TAS - MB"),
    ("M - Admin Building", "M-B02", "Mechanical - Admin Building", "Mechanical", "B02", "M - TAS Admin Building"),
    ("M-Refrigeration Room", "M-B03", "Mechanical - Refrigeration Building", "Mechanical", "B03", "M-TAS Refrigeration Room"),
    ("M - Electrical Room", "M-B04", "Mechanical - Electrical Building", "Mechanical", "B04", "M - TAS Electrical Room"),
    ("M - Utility Building", "M-B05", "Mechanical - Utility Building", "Mechanical", "B05", "M - TAS Utility Building"),
    ("M-Security Entrance", "M-B06", "Mechanical - Security Building", "Mechanical", "B06", "M-TAS Security Entrance"),
    ("M - Guard Room", "M-B07", "Mechanical - Guard Room", "Mechanical", "B07", None),
    ("M Site works", "M-SITE", "Mechanical - Site (Plumbing)", "Mechanical", "SITE", "M TAS Site works"),
]

# CostBreakdown rows 26..53 in sheet order -> bill key.
COST_BREAKDOWN_ROWS = {
    26: "DIV01", 27: "DIV02", 28: "DIV03", 29: "DIV04", 30: "DIV05", 31: "DIV07", 32: "DIV08",
    33: "DIV09", 34: "DIV10", 35: "DIV13", 36: "DIV14", 37: "DIV11",
    38: "E-B01", 39: "E-B02", 40: "E-B03", 41: "E-B04", 42: "E-B05", 43: "E-B06", 44: "E-B07", 45: "E-SITE",
    46: "M-B01", 47: "M-B02", 48: "M-B03", 49: "M-B04", 50: "M-B05", 51: "M-B06", 52: "M-B07", 53: "M-SITE",
}
BILL_META = {k: (label, disc, bldg) for _, k, label, disc, bldg, _ in BILL_SHEETS}
BILL_META["DIV01"] = ("Div 1 - General Requirements", "General Requirements", None)

# Man-hour columns in CostBreakdown row 5 (header row 4 names them x1..x22).
MANHOUR_COLUMNS = {
    "AP": "DIV01", "W": "DIV02", "X": "DIV03", "Y": "DIV04", "Z": "DIV05", "AA": "DIV07", "AB": "DIV08",
    "AC": "DIV09", "AD": "DIV10", "AE": "DIV11", "AF": "DIV13", "AG": "DIV14",
    "AH": "E-B01", "AI": "E-B02", "AJ": "E-B03", "AK": "E-B04", "AL": "E-B05", "AM": "E-B06",
    "AN": "E-B07", "AO": "E-SITE",
}

# TAD Summary rows -> bill key
TAD_SUMMARY_ROWS = {
    11: "DIV03", 13: "DIV07", 15: "DIV08", 17: "DIV09",
    20: "E-B01", 22: "E-B02", 24: "E-B03", 26: "E-B04", 28: "E-B05", 30: "E-B06", 32: "E-B07", 34: "E-SITE",
    36: "M-B01", 38: "M-B02", 40: "M-B03", 42: "M-B04", 44: "M-B05", 46: "M-B06", 49: "M-SITE",
}
BILL_SUMMARY_ROWS = {
    11: "DIV01", 13: "DIV02", 15: "DIV03", 17: "DIV04", 19: "DIV05", 21: "DIV07", 23: "DIV08", 25: "DIV09",
    27: "DIV10", 29: "DIV11", 31: "DIV13", 33: "DIV14", 35: "E-B01", 37: "E-B02", 39: "E-B03", 41: "E-B04",
    43: "E-B05", 45: "E-B06", 47: "E-B07", 49: "E-SITE", 51: "M-B01", 53: "M-B02", 55: "M-B03", 57: "M-B04",
    59: "M-B05", 61: "M-B06", 63: "M-B07", 65: "M-SITE",
}

FLAGS: list[dict] = []


def flag(area: str, item: str, detail: str, severity: str = "review") -> None:
    FLAGS.append({"area": area, "item": item, "detail": detail, "severity": severity})


def num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return None


def text(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def r2(v):
    return None if v is None else round(v, 2)


# ---------------------------------------------------------------- cost breakdown
def read_cost_breakdown(wb) -> dict:
    ws = wb["CostBreakdown"]
    g = lambda ref: ws[ref].value  # noqa: E731
    bills = []
    for row, key in COST_BREAKDOWN_ROWS.items():
        label, disc, bldg = BILL_META[key]
        direct = num(g(f"E{row}")) or 0.0
        bills.append({
            "key": key,
            "label": label,
            "sourceLabel": text(g(f"B{row}")),
            "discipline": disc,
            "building": bldg,
            "direct": r2(direct),
            "contingency": r2(num(g(f"H{row}"))),
            "siteEstablishment": r2(num(g(f"I{row}"))),
            "siteOverhead": r2(num(g(f"J{row}"))),
            "officeOverhead": r2(num(g(f"K{row}"))),
            "indirect": r2(num(g(f"L{row}"))),
            "directPlusIndirect": r2(num(g(f"N{row}"))),
            "profit": r2(num(g(f"P{row}"))),
            "selling": r2(num(g(f"R{row}"))),
            "markup": num(g(f"U{row}")),
            "rccAmount": r2(num(g(f"W{row}"))),
            "rccDifference": r2(num(g(f"X{row}"))),
            "manhours": None,
        })
    by_key = {b["key"]: b for b in bills}
    for col, key in MANHOUR_COLUMNS.items():
        v = num(g(f"{col}5"))
        by_key[key]["manhours"] = v
    for b in bills:
        if b["manhours"] is None:
            flag("Man-hours", b["label"],
                 "Man-hours are not given for this bill in the CostBreakdown sheet (mechanical bills are not in the man-hour summary).")
    rates = {}
    for row, grp in ((20, "Prem"), (21, "Arch"), (22, "Mech"), (23, "Electri")):
        rates[grp] = {
            "contingency": num(g(f"H{row}")), "siteEstablishment": num(g(f"I{row}")),
            "siteOverhead": num(g(f"J{row}")), "officeOverhead": num(g(f"K{row}")),
            "indirectTotal": num(g(f"L{row}")), "profit": num(g(f"P{row}")),
        }
    summary = {
        "totalManhours": num(g("S5")),
        "averageLabourRate": num(g("S6")),
        "labourCost": num(g("S7")),
        "materialCost": num(g("S8")),
        "equipmentCost": num(g("S9")),
        "subcontractCost": num(g("S10")),
        "projectDuration": text(g("S11")),
        "anticipatedStart": text(g("S12")),
        "numberOfFloors": num(g("S13")),
        "contractType": text(g("S14")),
        "builtUpArea": num(g("S15")),
        "grandTotal": {
            "direct": num(g("E55")), "indirect": num(g("L55")), "profit": num(g("P55")),
            "selling": num(g("R55")), "markup": num(g("U55")), "rateSellingPerM2": num(g("S55")),
        },
        "costSplitColumns": {},
    }
    # labour / material / equipment / subcon split per bill column (rows 7-10)
    for col, key in MANHOUR_COLUMNS.items():
        summary["costSplitColumns"][key] = {
            "labour": num(g(f"{col}7")), "material": num(g(f"{col}8")),
            "equipment": num(g(f"{col}9")), "subcontract": num(g(f"{col}10")),
        }
    if summary["anticipatedStart"].upper() in ("TBC", ""):
        flag("Programme", "Anticipated start date",
             "CostBreakdown lists the anticipated start date as 'TBC'. Completion dates cannot be calculated.")
    return {"bills": bills, "rates": rates, "summary": summary}


def read_named_summary(wb, sheet, rows) -> dict:
    ws = wb[sheet]
    out = {}
    for row, key in rows.items():
        v = ws[f"D{row}"].value
        out[key] = num(v)
        if num(v) is None:
            flag("Bill summary", f"{sheet}: {text(ws[f'B{row}'].value)}",
                 f"Value in source is '{v}' (formula error) - total cannot be read from the summary sheet.", "high")
    return out


# ---------------------------------------------------------------- item parsing
UNIT_SKIP = {"", "SAR", "SR", "NOTE", "ITEM"}
CODE_HEADING = re.compile(r"^\d+(\.\d+)*[a-z]?$", re.I)


def detect_direct(row, qty):
    """Return (direct_total, direct_rate) by finding the column pair whose rate*qty == total."""
    for t_idx, u_idx in ((7, 8), (8, 9)):
        t = num(row[t_idx]) if len(row) > t_idx else None
        u = num(row[u_idx]) if len(row) > u_idx else None
        if t is None or u is None:
            continue
        if qty in (None, 0):
            if t == 0:
                return t, u
            continue
        if abs(qty * u - t) <= max(2.0, 0.02 * abs(t)) or abs(abs(qty) * u - abs(t)) <= max(2.0, 0.02 * abs(t)):
            return t, u
    return None, None


BUILDING_PATTERNS = [
    ("B01", re.compile(r"\bmain (factory )?building\b|\bfactory building\b|\bproduction\b", re.I)),
    ("B02", re.compile(r"\badmin", re.I)),
    ("B03", re.compile(r"refrig|refig", re.I)),
    ("B04", re.compile(r"electrical (building|room|bldg)", re.I)),
    ("B05", re.compile(r"utility", re.I)),
    ("B06", re.compile(r"secu?ir?ty", re.I)),
    ("B07", re.compile(r"guard", re.I)),
    ("SITE", re.compile(r"underground tank|\bfence\b|external|site work|boundary wall|\bgate\b", re.I)),
]
FLOOR_PATTERNS = [
    ("Basement", re.compile(r"basement", re.I)),
    ("Ground Floor", re.compile(r"ground floor|\bGF\b", re.I)),
    ("First Floor", re.compile(r"first floor|1st floor", re.I)),
    ("Second Floor", re.compile(r"second floor|2nd floor", re.I)),
    ("Roof", re.compile(r"\broof (level|floor)\b", re.I)),
]


def infer_building(desc: str):
    hits = [b for b, p in BUILDING_PATTERNS if p.search(desc)]
    if not hits:
        return "GEN"
    if len(hits) > 1:
        return "MULTI"
    return hits[0]


def infer_floor(desc: str):
    for f, p in FLOOR_PATTERNS:
        if p.search(desc):
            return f
    return None


def parse_priced_sheet(ws, sheet_name: str, start_immediately: bool = False):
    """Parse a priced bill sheet into item rows.

    Columns: A item, B description, C unit, D qty, E rate, F amount, then direct total/rate
    in H/I or I/J depending on the sheet.
    """
    items = []
    started = start_immediately
    section = ""   # e.g. "15.1 PLUMBING"
    group = ""     # nearest coded heading text
    for idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        row = list(row) + [None] * (12 - len(row))
        a, b, c, d, e, f = row[0], row[1], row[2], row[3], row[4], row[5]
        if isinstance(a, float):
            a = ("%.6f" % a).rstrip("0").rstrip(".")
        bt, ct, at = text(b), text(c), text(a)
        if not started:
            if ct.upper() == "UNIT":
                started = True
            continue
        if ct.upper() == "UNIT":
            continue
        unit_ok = ct and ct.upper() not in UNIT_SKIP and len(ct) <= 12
        qty, rate, amount = num(d), num(e), num(f)
        if unit_ok and (qty is not None or rate is not None or amount is not None):
            direct, direct_rate = detect_direct(row, qty)
            desc = bt
            short_desc = len(desc) < 45 or (at and not CODE_HEADING.match(at.replace(" ", "")))
            full = f"{group} - {desc}" if group and short_desc and group != desc else desc
            items.append({
                "row": idx,
                "code": at,
                "section": section,
                "group": group,
                "description": desc,
                "fullDescription": full,
                "unit": ct,
                "qty": qty,
                "rate": rate,
                "amount": amount,
                "direct": direct,
                "directRate": direct_rate,
                "note": text(e) if isinstance(e, str) else "",
            })
            continue
        # headings
        if bt and not unit_ok:
            up = bt.upper()
            if up.startswith(("TO COLLECTION", "SUB TOTAL", "PAGE TOTAL", "TOTAL AMOUNT", "TOTAL")):
                continue
            code = at.replace(" ", "")
            if code and CODE_HEADING.match(code):
                if code.count(".") <= 1 and len(bt) < 90:
                    section = f"{code} {bt}".strip()
                    group = bt
                else:
                    group = bt[:220]
            elif not code and not group and len(bt) < 120 and not up.startswith(("NOTE", "REF", "CONTRACTOR", "(")):
                # un-numbered heading when no coded heading is active
                group = bt[:220]
    return items


def norm_desc(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())[:160]


def match_tad(bill_items, tad_items, bill_key):
    """Attach tender-adjustment quantities to bill items by code + description + unit."""
    index = {}
    for it in bill_items:
        index.setdefault((it["code"], norm_desc(it["description"]), it["unit"].upper()), []).append(it)
    by_desc = {}
    for it in bill_items:
        by_desc.setdefault((norm_desc(it["description"]), it["unit"].upper()), []).append(it)
    unmatched = []
    for t in tad_items:
        if not t["qty"] and not t["amount"]:
            continue
        key = (t["code"], norm_desc(t["description"]), t["unit"].upper())
        cands = index.get(key) or by_desc.get((norm_desc(t["description"]), t["unit"].upper())) or []
        # prefer the candidate with the same rate
        cand = None
        for c in cands:
            if c.get("_tadUsed"):
                continue
            same_sell = t["rate"] is not None and c["rate"] is not None and abs(c["rate"] - t["rate"]) < 0.05
            same_direct = (t["directRate"] is not None and c["directRate"] is not None
                           and abs(abs(c["directRate"]) - abs(t["directRate"])) <= max(0.1, 0.01 * abs(c["directRate"])))
            if same_sell or same_direct or t["rate"] is None or c["rate"] is None:
                cand = c
                break
        if cand is None:
            unmatched.append(t)
            continue
        cand["_tadUsed"] = True
        cand["tadQty"] = t["qty"]
        cand["tadAmount"] = t["amount"]
        cand["tadDirect"] = t["direct"]
        cand["tadRate"] = t["rate"]
    return unmatched


def parse_bills(wb):
    items = []
    tad_unmatched = []
    for sheet, key, label, disc, bldg, tad in BILL_SHEETS:
        ws = wb[sheet]
        bill_items = parse_priced_sheet(ws, sheet)
        tad_items = parse_priced_sheet(wb[tad], tad, start_immediately=True) if tad else []
        um = match_tad(bill_items, tad_items, key)
        for t in um:
            t.update({"bill": key, "billLabel": label, "discipline": disc,
                      "building": bldg or infer_building(f"{t['group']} {t['description']}"),
                      "floor": infer_floor(f"{t['group']} {t['description']}"), "sheet": tad})
            tad_unmatched.append(t)
        for n, it in enumerate(bill_items):
            it.pop("_tadUsed", None)
            ctx = f"{it['group']} {it['description']}"
            it.update({
                "id": f"{key}-{it['row']}",
                "bill": key,
                "billLabel": label,
                "discipline": disc,
                "building": bldg or infer_building(ctx),
                "floor": infer_floor(ctx),
                "sheet": sheet,
                "tadQty": it.get("tadQty"),
                "tadAmount": it.get("tadAmount"),
                "tadDirect": it.get("tadDirect"),
                "hasTad": tad is not None,
            })
            items.append(it)
    return items, tad_unmatched


def sheet_total(ws, label_col="B", value_col="F", label="TOTAL AMOUNT"):
    for row in ws.iter_rows(values_only=True):
        if text(row[1]).upper().startswith(label):
            return row[5]
    return None


# ---------------------------------------------------------------- R4 measured quantities
R4_FILES = {
    "M-B01": "B01 - Main Building R4.xlsx", "M-B02": "B02 - Admin Building R4.xlsx",
    "M-B03": "B03- Refrigeration bldg R4.xlsx", "M-B04": "B04- Electrical Building R4.xlsx",
    "M-B05": "B05 - Utility Building R4.xlsx", "M-B06": "B06- Security Buiding R4.xlsx",
    "M-B07": "B07- Guard Room  R4.xlsx", "M-SITE": "Site - Plumbing  R4.xlsx",
}


def read_r4_actuals(src: Path):
    """Read the 'Actual QTY' column of the mechanical R4 take-off workbooks."""
    out = {}
    for key, fname in R4_FILES.items():
        p = src / fname
        if not p.exists():
            flag("Quantities", fname, "Mechanical R4 take-off workbook not found.")
            continue
        wb = openpyxl.load_workbook(p, data_only=True, read_only=True)
        ws = wb.worksheets[0]
        actual_col = None
        rows = []
        for row in ws.iter_rows(values_only=True):
            row = list(row)
            hdr = [text(v).upper() for v in row]
            if "UNIT" in hdr and actual_col is None:
                for i, h in enumerate(hdr):
                    if h.startswith("ACTUAL"):
                        actual_col = i
                continue
            if actual_col is None:
                continue
            unit = text(row[2]) if len(row) > 2 else ""
            if unit and unit.upper() not in UNIT_SKIP:
                rows.append({
                    "code": text(row[0]), "description": text(row[1]), "unit": unit,
                    "qty": num(row[3]), "actual": num(row[actual_col]) if len(row) > actual_col else None,
                })
        out[key] = {"file": fname, "rows": rows, "hasActualColumn": actual_col is not None}
    return out


# ---------------------------------------------------------------- submission plans & brands
def lead_weeks(s: str):
    s = text(s).upper()
    m = re.findall(r"(\d+(?:\.\d+)?)", s)
    if not m:
        return None, None
    vals = [float(x) for x in m]
    lo, hi = min(vals), max(vals)
    if "DAY" in s:
        lo, hi = lo / 7.0, hi / 7.0
    return round(lo, 1), round(hi, 1)


def read_mech_plan(src: Path):
    wb = openpyxl.load_workbook(src / MECH_PLAN_FILE, data_only=True)
    ws = wb.worksheets[0]
    items = []
    for row in ws.iter_rows(min_row=15, values_only=True):
        sl, sub, disc, desc, mfr, sup, spec = row[0], row[1], row[4], row[5], row[6], row[7], row[8]
        if not text(desc):
            continue
        lt = text(row[15])
        lo, hi = lead_weeks(lt)
        items.append({
            "ref": f"ME.{int(float(sl)):02d}" if text(sl) else "",
            "_mfrRaw": None,
            "submittalNo": text(sub) or None,
            "discipline": "Mechanical",
            "system": text(disc).title(),
            "material": text(desc),
            "manufacturers": [m.strip() for m in re.split(r"[/,\n]", re.sub(r"-\s*SUPPLIER.*$", "", text(mfr)))
                              if m.strip() and "approved equal" not in m.lower() and "supplier" not in m.lower()],
            "manufacturerText": text(mfr),
            "supplier": text(sup),
            "asSpecified": text(spec).upper() or None,
            "longShort": text(row[14]).upper() or None,
            "leadTimeText": lt or None,
            "leadMinWeeks": lo,
            "leadMaxWeeks": hi,
            "submissionPlanned": text(row[19]) or None,
            "approvalStatus": text(row[22]) or None,
            "source": MECH_PLAN_FILE,
        })
    meta = {
        "updatedOn": text(ws["AP2"].value)[:10],
        "pending": num(ws["Z4"].value), "total": num(ws["Z5"].value), "approved": 0,
    }
    return items, meta


def electrical_plan():
    items = []
    for it in ELECTRICAL_PLAN:
        lo, hi = lead_weeks(it["lead"])
        items.append({
            "ref": it["ref"], "submittalNo": it["ref"], "discipline": "Electrical",
            "system": it["system"], "material": it["material"],
            "manufacturers": [m for m, _ in it["options"]],
            "manufacturerText": " / ".join(m for m, _ in it["options"]),
            "supplier": " / ".join(s for _, s in it["options"]),
            "asSpecified": "YES", "longShort": it["ls"], "leadTimeText": it["lead"] + " weeks",
            "leadMinWeeks": lo, "leadMaxWeeks": hi, "submissionPlanned": "TBC", "approvalStatus": "P",
            "source": "10.4 Electrical Material Submission Plan.pdf",
        })
    return items


def convert_doc(src: Path) -> Path:
    doc = src / BRANDS_FILE
    out = Path(tempfile.mkdtemp()) / "brands.docx"
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        raise SystemExit("LibreOffice (soffice) is required to read the .doc manufacturers list")
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(doc, tmp / "brands.doc")
    subprocess.run([exe, "--headless", "--convert-to", "docx", "--outdir", str(tmp), str(tmp / "brands.doc")],
                   check=True, capture_output=True)
    shutil.move(tmp / "brands.docx", out)
    return out


def read_specified_brands(src: Path):
    import docx  # python-docx

    d = docx.Document(str(convert_doc(src)))
    t = d.tables[0]
    category = None
    out = []
    for r in t.rows:
        cells = [c.text.strip() for c in r.cells]
        first, mat = cells[0], cells[1]
        # manufacturer = first cell after the material that differs from it (mechanical rows repeat the material)
        mfr = next((c for c in cells[2:] if c and c != mat), "")
        if first.upper() in ("CIVIL& ARCHITECTURAL", "ELECTRICAL", "MECHANICAL") or (not mfr and first and not first.strip().isdigit() and first.upper() != "MATERIAL"):
            if first.upper().startswith(("CIVIL", "ELECTRICAL", "MECHANICAL")):
                category = {"CIVIL": "Civil & Architectural", "ELECTRICAL": "Electrical", "MECHANICAL": "Mechanical"}[first.upper().split("&")[0].split()[0]]
            continue
        if first.upper() == "MATERIAL" or not mat:
            continue
        if not first.strip().rstrip().isdigit() or not mfr:
            continue
        out.append({
            "category": category,
            "no": int(first.strip()),
            "key": f"{category[:4].upper()}-{int(first.strip())}",
            "material": re.sub(r"\s+", " ", mat),
            "manufacturersText": re.sub(r"\s+", " ", mfr.replace("�", " ")),
        })
    # de-duplicate (the civil table repeats item 20 on a page break)
    seen, uniq = set(), []
    for s in out:
        k = (s["category"], s["material"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(s)
    notes = []
    for p in d.paragraphs:
        tx = p.text.strip()
        if tx.upper().startswith("NOTE") or tx.startswith("Client authorized"):
            notes.append(tx)
    for row in t.rows:
        for c in row.cells:
            if c.text.strip().upper().startswith("NOTE:") and c.text.strip() not in notes:
                notes.append(c.text.strip())
    return uniq, notes


def brand_norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def brand_matches(name: str, spec_text: str) -> bool:
    spec_tokens = [brand_norm(x) for x in re.split(r"[,/;()\n]| or | and |&", spec_text) if brand_norm(x)]
    spec_all = brand_norm(spec_text)
    for cand in {brand_norm(name), BRAND_ALIASES.get(brand_norm(name), "")}:
        if not cand:
            continue
        if cand in spec_tokens:
            return True
        if len(cand) >= 4 and cand in spec_all:
            return True
        if any(len(t) >= 3 and t in cand for t in spec_tokens):
            return True
    return False


def compare_brands(plan_items, specified):
    spec_by_key = {s["key"]: s for s in specified}
    rows = []
    for it in plan_items:
        keys = BRAND_MAP.get(it["ref"])
        spec_entries = [spec_by_key[k] for k in (keys or []) if k in spec_by_key]
        spec_text = " ; ".join(s["manufacturersText"] for s in spec_entries)
        results = []
        for m in it["manufacturers"]:
            if not spec_entries:
                status = "No specified list"
            else:
                status = "Compliant" if brand_matches(m, spec_text) else "Deviation"
            results.append({"manufacturer": m, "status": status,
                            "chineseOrigin": brand_norm(m) in CHINESE_ORIGIN_BRANDS})
        if not spec_entries:
            overall = "No specified list"
        elif all(r["status"] == "Compliant" for r in results):
            overall = "Compliant"
        elif any(r["status"] == "Compliant" for r in results):
            overall = "Partial - alternative proposed"
        else:
            overall = "Deviation"
        if overall == "Deviation":
            approval = "Consultant approval required - no proposed brand is on the preferred list"
        elif overall.startswith("Partial"):
            approval = "Approval required only if the non-listed alternative is selected"
        elif overall == "No specified list":
            approval = "No preferred-list entry - confirm acceptable brands with consultant"
        else:
            approval = "Standard material submittal"
        if any(r["chineseOrigin"] for r in results):
            approval += "; Chinese-origin brand proposed (spec note: Chinese origin not accepted)"
        rows.append({
            "ref": it["ref"], "discipline": it["discipline"], "system": it["system"], "material": it["material"],
            "specifiedItems": [s["material"] for s in spec_entries],
            "specified": spec_text or None,
            "proposed": it["manufacturerText"], "supplier": it["supplier"],
            "manufacturerResults": results, "status": overall, "approval": approval,
            "planSaysAsSpecified": it["asSpecified"], "source": it["source"],
            "leadTimeText": it["leadTimeText"],
        })
        if overall == "No specified list":
            flag("Brands", f"{it['ref']} {it['material']}",
                 "No matching item in the preferred manufacturers list - comparison not possible.")
    return rows


def value_engineering(items):
    out = []
    for ve in VALUE_ENGINEERING:
        m = ve.get("match", {})
        pat = re.compile(m["pattern"], re.I) if m.get("pattern") else None
        sel = []
        for it in items:
            if it["bill"] not in m.get("bills", []):
                continue
            ctx = f"{it['section']} {it['group']} {it['description']}"
            if (pat and pat.search(ctx)) or (it["code"] in m.get("codes", [])):
                sel.append(it)
        e = {k: v for k, v in ve.items() if k != "match"}
        e["linkedItems"] = [i["id"] for i in sel]
        e["valueAtStake"] = r2(sum(i["amount"] or 0 for i in sel)) if sel else None
        e["directAtStake"] = r2(sum(i["direct"] or 0 for i in sel)) if sel else None
        e["estimatedSaving"] = None
        if not sel:
            flag("Value engineering", ve["title"], "No priced BOQ item could be linked; value at stake unavailable.")
        out.append(e)
    return out


# ---------------------------------------------------------------- general notes / scope
def general_notes(wb):
    ws = wb["M- Main Building"]
    notes = []
    for row in ws.iter_rows(min_row=1, max_row=48, values_only=True):
        a, b = row[0], text(row[1])
        if isinstance(a, (int, float)) and b:
            notes.append({"no": int(a), "text": b})
        elif b and notes and not isinstance(a, (int, float)):
            notes[-1]["text"] += " " + b
    return notes


def price_tags(wb):
    ws = wb["Price tags & assumptions"]
    out = []
    for row in ws.iter_rows(min_row=4, values_only=True):
        if text(row[1]):
            out.append({"no": int(float(text(row[0]))), "text": text(row[1])})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(ROOT / "source-data"))
    ap.add_argument("--out", default=str(ROOT / "public" / "data" / "dashboard-data.json"))
    args = ap.parse_args()
    src = Path(args.src)

    print("Reading bill workbook (large file, ~20 s)...")
    wb = openpyxl.load_workbook(src / BILL_FILE, data_only=True)

    cover = [text(c.value) for c in wb["Cover"]["A"] if text(c.value)]
    cb = read_cost_breakdown(wb)
    bill_summary = read_named_summary(wb, "BILL SUMMARY", BILL_SUMMARY_ROWS)
    tad_summary = read_named_summary(wb, "TAD Summary", TAD_SUMMARY_ROWS)
    tad_summary_total = num(wb["TAD Summary"]["D51"].value)

    items, tad_unmatched = parse_bills(wb)

    # reconcile item sums against sheet totals and cost breakdown
    recon = []
    for sheet, key, label, disc, bldg, tad in BILL_SHEETS:
        its = [i for i in items if i["bill"] == key]
        sell = sum(i["amount"] or 0 for i in its)
        direct = sum(i["direct"] or 0 for i in its)
        tad_sell = sum(i["tadAmount"] or 0 for i in its) + sum(t["amount"] or 0 for t in tad_unmatched if t["bill"] == key)
        cbrow = next(b for b in cb["bills"] if b["key"] == key)
        recon.append({
            "bill": key, "label": label, "itemsParsed": len(its),
            "itemSelling": r2(sell), "itemDirect": r2(direct),
            "billSummarySelling": bill_summary.get(key), "costBreakdownSelling": cbrow["selling"],
            "costBreakdownDirect": cbrow["direct"],
            "tadItemSelling": r2(tad_sell) if tad else None, "tadSummarySelling": tad_summary.get(key),
        })
        if cbrow["selling"] and abs(sell - cbrow["selling"]) > max(5000, 0.01 * cbrow["selling"]):
            flag("Reconciliation", label,
                 f"Sum of priced BOQ items (SAR {sell:,.0f}) differs from CostBreakdown selling total (SAR {cbrow['selling']:,.0f}). "
                 "Some items may be lump-sum or carried in collection pages; item-level analysis covers the parsed items only.")
        bs = bill_summary.get(key)
        if bs is not None and cbrow["selling"] and abs(bs - cbrow["selling"]) > max(5000, 0.01 * cbrow["selling"]):
            flag("Reconciliation", label,
                 f"BILL SUMMARY shows SAR {bs:,.0f} while CostBreakdown selling is SAR {cbrow['selling']:,.0f}.", "high")
        if tad and tad_summary.get(key) is not None and abs(tad_sell - tad_summary[key]) > 1000:
            flag("Tender adjustment", label,
                 f"Item-level adjustment (SAR {tad_sell:,.0f}) differs from TAD Summary (SAR {tad_summary[key]:,.0f}).")
    if "M-B07" not in tad_summary:
        flag("Tender adjustment", "Mechanical - Guard Room", "No tender adjustment sheet exists for this bill.")

    r4 = read_r4_actuals(src)
    mech_plan, mech_meta = read_mech_plan(src)
    elec_plan = electrical_plan()
    specified, spec_notes = read_specified_brands(src)
    brands = compare_brands(elec_plan + mech_plan, specified)

    flag("Project details", "Number of offices",
         "Office count is not stated in the BOQ, cost breakdown or site plan (AR-A1-010).", "review")
    flag("Project details", "Floors per building",
         "Only the overall 'NUMBER OF FLOORS = 2' (CostBreakdown) and 'ADMIN AREA (2 FLOORS)' (AR-A1-010) are given. "
         "Floors for other buildings are not stated.")
    flag("Project details", "Built-up area",
         f"CostBreakdown uses BUILD UP AREA = {cb['summary']['builtUpArea']:,.0f} m2 while the site plan Land Utility Schedule "
         f"gives BUILT UP AREA = {DRAWING_AREAS['builtUpArea']:,.2f} m2 (footprint). Confirm which basis applies.", "high")
    flag("Programme", "Estimated duration in days",
         f"CostBreakdown states '{cb['summary']['projectDuration']}'. Converted to days at 365/12 days per month for comparison.")
    flag("Long lead items", "Submittal approval and PO dates",
         "Both submission plans show planned submission 'TBC' and no PO / delivery dates; programme impact is based on lead time only.")
    flag("Floors", "Floor filter",
         "The BOQs are organised by building, not by floor. Only items whose description names a floor can be filtered by floor.")

    data = {
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "project": {
            "name": "AQUAT Makkah Factory 2132",
            "client": "AQUAT Food Industrial Company (شركة اقوات للصناعات الغذائية)",
            "location": "MODON Industrial City, Makkah, KSA",
            "mainContractor": "Al Ramsat Contracting Co.",
            "logo": "./logo.jpg",
            "projectManagement": "TYA & Associates",
            "consultant": "Talal Yahya Ashgan Engineering Consulting Co. (per AR-A1-010 title block)",
            "tenderDate": next((c for c in cover if "2026" in c), None),
            "contractType": cb["summary"]["contractType"],
            "currency": "SAR",
        },
        "buildings": BUILDINGS,
        "costBreakdown": cb,
        "billSummary": bill_summary,
        "tadSummary": {"byBill": tad_summary, "total": tad_summary_total},
        "reconciliation": recon,
        "items": items,
        "tadUnmatched": tad_unmatched,
        "r4Actuals": r4,
        "programme": {
            "specifiedDays": SPECIFIED_DURATION_DAYS,
            "specifiedSource": "Project brief (375 days)",
            "estimatedText": cb["summary"]["projectDuration"],
            "estimatedSource": "x.Bill workbook, CostBreakdown sheet (PROJECT DURATION); preliminaries priced for 10 months",
            "anticipatedStart": cb["summary"]["anticipatedStart"],
        },
        "site": DRAWING_AREAS,
        "priceTags": price_tags(wb),
        "generalNotes": general_notes(wb),
        "submissionPlans": {"items": elec_plan + mech_plan, "mechanicalMeta": mech_meta,
                             "electricalMeta": {"updatedOn": "2026-09-09", "pending": 43, "total": 43, "approved": 0}},
        "specifiedBrands": specified,
        "specNotes": spec_notes,
        "brandComparison": brands,
        "valueEngineering": value_engineering(items),
        "dataFlags": FLAGS,
        "sources": [
            {"file": BILL_FILE, "used": "Cost breakdown, bill summary, priced BOQ items, tender adjustments, price tags & assumptions"},
            {"file": "B01..B07 + Site - Plumbing R4.xlsx", "used": "Mechanical measured (Actual) quantities"},
            {"file": MECH_PLAN_FILE, "used": "Mechanical proposed manufacturers and lead times"},
            {"file": "10.4 Electrical Material Submission Plan.pdf", "used": "Electrical proposed manufacturers and lead times (transcribed)"},
            {"file": BRANDS_FILE, "used": "Specified (preferred) manufacturers"},
            {"file": "AR-A1-010.pdf", "used": "Site areas, building list, heights (transcribed from Land Utility Schedule)"},
        ],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str))
    print(f"Wrote {out} ({out.stat().st_size/1024:,.0f} KB): {len(items)} BOQ items, {len(brands)} brand rows, {len(FLAGS)} data flags")


if __name__ == "__main__":
    main()
