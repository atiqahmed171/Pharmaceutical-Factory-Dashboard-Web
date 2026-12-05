"""Generic BOQ table parser.

Works on a list of rows (lists of cell values) so the same logic serves Excel sheets, CSV files and
tables found in PDF / Word documents.  It finds the header row, maps columns by their header text, then
walks the rows keeping track of section / group headings and multi-line descriptions.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Optional

HEADER_SYNONYMS: dict[str, list[str]] = {
    "code": ["item no", "item code", "item", "ref", "s.no", "s/n", "sn", "no.", "code", "sr", "serial", "b.o.q ref"],
    "description": ["description", "item description", "particulars", "scope", "work description", "desc"],
    "unit": ["unit", "uom", "u.o.m", "units"],
    "qty": ["qty", "quantity", "boq qty", "tender qty", "est qty", "quantities"],
    "actual_qty": ["actual qty", "actual quantity", "measured qty", "measured quantity", "revised qty",
                   "adjusted qty", "actual", "remeasured qty", "new qty"],
    "unit_rate": ["u/price", "unit price", "unit rate", "rate", "u.price", "price/unit", "unit cost"],
    "amount": ["total price", "total amount", "amount", "total", "total cost", "value", "extended price"],
    "material": ["material", "material cost", "mat cost", "supply"],
    "labour": ["labour", "labor", "labour cost", "labor cost", "installation"],
    "equipment": ["equipment", "plant", "equipment cost"],
    "subcontract": ["subcontract", "sub-contract", "subcon", "sub contractor"],
    "direct_cost": ["direct cost", "total direct", "direct amount", "cost"],
    "manhours": ["manhours", "man-hours", "man hours", "mhrs", "mh"],
    "brand": ["brand", "make", "manufacturer", "model"],
    "supplier": ["supplier", "vendor", "subcontractor name"],
}
SKIP_UNITS = {"UNIT", "RATE", "AMOUNT", "QTY", "SAR", "SR", "TOTAL"}
TOTAL_RE = re.compile(r"^(sub[\s-]*total|total|grand total|page total|carried|to collection|brought forward|"
                      r"collection|summary)\b", re.I)
CODE_RE = re.compile(r"^[A-Z]?\d+(\.\d+)*[a-z]?$|^[A-Z]{1,2}$|^[ivx]+$", re.I)


def _txt(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        v = ("%.6f" % v).rstrip("0").rstrip(".")
    return re.sub(r"\s+", " ", str(v)).strip()


def _num(v: Any) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("SAR", "").replace("SR", "").strip()
    if s in ("", "-", "--"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        f = float(s)
        return -f if neg else f
    except ValueError:
        return None


def _match_header(cell: str) -> Optional[str]:
    c = cell.lower().replace("\n", " ").strip().rstrip(":")
    c = re.sub(r"\s+", " ", c)
    if not c or len(c) > 40:
        return None
    # exact first, then prefix; longer synonyms win (e.g. "actual qty" before "qty")
    best = None
    best_len = 0
    for field, syns in HEADER_SYNONYMS.items():
        for s in syns:
            if c == s or c.startswith(s + " ") or c.startswith(s + "(") or c.startswith(s + ".") or c.endswith(" " + s):
                if len(s) > best_len:
                    best, best_len = field, len(s)
    return best


def find_header(rows: list[list[Any]], max_scan: int = 120) -> Optional[tuple[int, dict[str, int]]]:
    """Return (row_index, {field: col}) for the first row that looks like a BOQ header."""
    for i, row in enumerate(rows[:max_scan]):
        cols: dict[str, int] = {}
        for j, v in enumerate(row):
            f = _match_header(_txt(v))
            if f and f not in cols:
                cols[f] = j
        numeric = {"qty", "unit_rate", "amount", "actual_qty", "direct_cost", "material", "labour"}
        if "description" in cols and len(numeric & cols.keys()) >= 1 and ("unit" in cols or "qty" in cols or "amount" in cols):
            # header may continue on the next row (two-row headers)
            if i + 1 < len(rows):
                for j, v in enumerate(rows[i + 1]):
                    f = _match_header(_txt(v))
                    if f and f not in cols and j not in cols.values():
                        cols[f] = j
            return i, cols
    return None


def parse_table(rows: list[list[Any]], *, ref_prefix: str = "", row_offset: int = 1) -> dict:
    """Parse rows into BOQ items.  Returns {items, header_row, columns, stated_totals, headings}."""
    found = find_header(rows)
    if not found:
        return {"items": [], "header_row": None, "columns": {}, "stated_totals": [], "headings": []}
    h, cols = found
    get = lambda row, f: row[cols[f]] if f in cols and cols[f] < len(row) else None  # noqa: E731
    items: list[dict] = []
    stated: list[dict] = []
    headings: list[str] = []
    section = ""
    group = ""
    pending: list[str] = []          # description lines with no quantity yet
    last_code_heading = ""
    for i in range(h + 1, len(rows)):
        row = rows[i]
        if not any(_txt(c) for c in row):
            continue
        code = _txt(get(row, "code"))
        desc = _txt(get(row, "description"))
        unit = _txt(get(row, "unit"))
        qty = _num(get(row, "qty"))
        rate = _num(get(row, "unit_rate"))
        amount = _num(get(row, "amount"))
        actual = _num(get(row, "actual_qty"))
        ref = f"{ref_prefix}{i + row_offset}"
        # repeated header rows (page breaks)
        if _match_header(desc) == "description" and _match_header(unit or "") == "unit":
            continue
        if desc and TOTAL_RE.match(desc) and (amount is not None or qty is None):
            if amount is not None:
                stated.append({"label": desc[:120], "amount": amount, "ref": ref})
            continue
        unit_ok = bool(unit) and unit.upper() not in SKIP_UNITS and len(unit) <= 15 and not _num(unit)
        has_numbers = any(v is not None for v in (qty, rate, amount, actual))
        if (unit_ok and has_numbers) or (qty is not None and (rate is not None or amount is not None)):
            if not desc and pending:
                desc = pending[-1]
            context = " ".join(x for x in (group, " ".join(pending[:-1] if desc == (pending[-1] if pending else None) else pending)) if x)
            items.append({
                "source_ref": ref,
                "section": section or None,
                "group": (group or "")[:300] or None,
                "item_code": code or None,
                "description": desc,
                "context": context[:600],
                "unit": unit or None,
                "qty": qty,
                "unit_rate": rate,
                "amount": amount,
                "actual_qty": actual,
                "material": _num(get(row, "material")),
                "labour": _num(get(row, "labour")),
                "equipment": _num(get(row, "equipment")),
                "subcontract": _num(get(row, "subcontract")),
                "direct_cost": _num(get(row, "direct_cost")),
                "manhours": _num(get(row, "manhours")),
                "brand": _txt(get(row, "brand")) or None,
                "supplier": _txt(get(row, "supplier")) or None,
            })
            pending = []
            continue
        # heading / description continuation
        if desc:
            c = code.replace(" ", "")
            if c and CODE_RE.match(c) and re.match(r"^\d", c):
                depth = c.count(".")
                if depth <= 1 and len(desc) < 100:
                    section = f"{c} {desc}"
                    group = ""
                    headings.append(section)
                else:
                    group = f"{c} {desc}"
                last_code_heading = c
                pending = []
            elif not code and not has_numbers and group and pending == [] and len(desc) > 0 and last_code_heading:
                # continuation line of the current group's description
                group = (group + " " + desc)[:600]
            elif not code and not has_numbers and not section and len(desc) < 80 and desc.isupper():
                section = desc
                headings.append(section)
            else:
                pending.append(desc)
    return {"items": items, "header_row": h + row_offset, "columns": cols, "stated_totals": stated, "headings": headings}


def rows_from_iter(it: Iterable) -> list[list[Any]]:
    return [list(r) for r in it]
