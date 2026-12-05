"""Validation of extracted data: arithmetic, completeness, duplicates and consistency."""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Optional

from .disciplines import DISCIPLINES


def norm(s: Optional[str]) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def close(a: float, b: float, rel: float = 0.005, abs_tol: float = 1.0) -> bool:
    return abs(a - b) <= max(abs_tol, rel * max(abs(a), abs(b)))


def issue(severity: str, code: str, message: str, **extra: Any) -> dict:
    return {"severity": severity, "code": code, "message": message, **extra}


def validate_item(it: dict) -> list[dict]:
    out: list[dict] = []
    q, r, a = it.get("qty"), it.get("unit_rate"), it.get("amount")
    if not (it.get("description") or "").strip():
        out.append(issue("error", "missing_description", "Description is missing"))
    if q is None and a is None:
        out.append(issue("warning", "missing_qty", "Quantity is missing"))
    if not it.get("unit") and q is not None:
        out.append(issue("warning", "missing_unit", "Unit is missing"))
    if q is not None and r is None and a in (None, 0):
        out.append(issue("info", "unpriced", "Item is not priced (no unit rate or amount)"))
    if q is not None and r is not None and a is not None and not close(q * r, a):
        out.append(issue("error", "math_mismatch",
                         f"Qty x rate = {q * r:,.2f} but amount = {a:,.2f} (difference {a - q * r:,.2f})",
                         expected=round(q * r, 2)))
    for f in ("qty", "unit_rate", "amount", "direct_cost"):
        v = it.get(f)
        if v is not None and v < 0:
            out.append(issue("warning", "negative", f"{f.replace('_', ' ')} is negative ({v:,.2f})"))
    parts = [it.get(k) for k in ("material", "labour", "equipment", "subcontract")]
    if it.get("direct_cost") is not None and any(p is not None for p in parts):
        s = sum(p or 0 for p in parts)
        if not close(s, it["direct_cost"]):
            out.append(issue("error", "direct_mismatch",
                             f"Material+labour+equipment+subcontract = {s:,.2f} but direct cost = "
                             f"{it['direct_cost']:,.2f}"))
    if it.get("direct_cost") and a and it["direct_cost"] > a > 0:
        out.append(issue("warning", "below_cost", "Selling amount is below the direct cost"))
    if it.get("discipline") and it["discipline"] not in DISCIPLINES:
        out.append(issue("warning", "unknown_discipline", f"Discipline '{it['discipline']}' is not recognised"))
    if not it.get("discipline"):
        out.append(issue("info", "no_discipline", "Discipline could not be identified"))
    return out


def find_duplicates(items: list[dict]) -> dict[int, list[dict]]:
    """Return {index: [issue]} for items that repeat within the same document."""
    by_key: dict[tuple, list[int]] = defaultdict(list)
    for i, it in enumerate(items):
        d = norm(it.get("description"))
        if len(d) < 6:
            continue
        key = (it.get("building") or "", it.get("section") or "", norm(it.get("item_code")), d,
               norm(it.get("unit")), it.get("qty"), it.get("unit_rate"))
        by_key[key].append(i)
    out: dict[int, list[dict]] = defaultdict(list)
    for idxs in by_key.values():
        if len(idxs) > 1:
            refs = ", ".join(str(items[i].get("source_ref") or i) for i in idxs)
            for i in idxs:
                out[i].append(issue("warning", "duplicate", f"Possible duplicate of lines {refs}"))
    return out


def validate_cost_line(cl: dict) -> list[dict]:
    out: list[dict] = []
    parts = [cl.get(k) for k in ("material", "labour", "equipment", "subcontract")]
    d = cl.get("direct_cost")
    if d is not None and all(p is not None for p in parts) and not close(sum(parts), d, rel=0.002, abs_tol=5):
        out.append(issue("warning", "direct_mismatch",
                         f"Material+labour+equipment+subcontract = {sum(parts):,.0f} but direct = {d:,.0f}"))
    if all(cl.get(k) is not None for k in ("direct_cost", "overhead", "profit", "selling")):
        s = cl["direct_cost"] + cl["overhead"] + cl["profit"]
        if not close(s, cl["selling"], rel=0.002, abs_tol=5):
            out.append(issue("error", "selling_mismatch",
                             f"Direct + overhead + profit = {s:,.0f} but selling = {cl['selling']:,.0f}"))
    if d is None:
        out.append(issue("warning", "missing_direct", "Direct cost not given"))
    if cl.get("manhours") is None:
        out.append(issue("info", "missing_manhours", "Man-hours not given"))
    return out


def validate_document(items: list[dict], cost_lines: list[dict], stated_totals: list[dict]) -> list[dict]:
    out: list[dict] = []
    if not items and not cost_lines:
        out.append(issue("warning", "no_data", "No quantified or priced lines were found in this document"))
    total = sum(it.get("amount") or 0 for it in items)
    if stated_totals and total:
        biggest = max(stated_totals, key=lambda t: abs(t.get("amount") or 0))
        if biggest.get("amount") and not close(total, biggest["amount"], rel=0.01, abs_tol=10):
            out.append(issue("warning", "total_mismatch",
                             f"Sum of extracted line amounts ({total:,.2f}) differs from the document's stated "
                             f"'{biggest.get('label')}' ({biggest['amount']:,.2f}). Some lines may be missing "
                             f"or the total may include items not itemised.", ref=biggest.get("ref")))
    n_unpriced = sum(1 for it in items if it.get("unit_rate") is None and not it.get("amount"))
    if items and n_unpriced == len(items):
        out.append(issue("info", "unpriced_document",
                         "No line in this document carries a rate or amount (quantity-only document)."))
    n_no_disc = sum(1 for it in items if not it.get("discipline"))
    if n_no_disc:
        out.append(issue("info", "no_discipline", f"{n_no_disc} line(s) without an identified discipline"))
    n_no_bldg = sum(1 for it in items if not it.get("building"))
    if items and n_no_bldg:
        out.append(issue("info", "no_building",
                         f"{n_no_bldg} line(s) without a building; they show as 'Unassigned' in building views"))
    return out
