"""Revision comparison: added / deleted / modified lines and the cost impact between two document revisions."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Optional

from .validate import norm


def _keys(it: dict) -> list[tuple]:
    d = norm(it.get("description"))[:120]
    b = it.get("building") or ""
    u = norm(it.get("unit"))
    sec = norm(it.get("section"))[:40]
    return [(b, sec, norm(it.get("item_code")), d, u), (b, d, u), (d,)]


def _val(it: dict) -> Optional[float]:
    if it.get("amount") is not None:
        return it["amount"]
    if it.get("qty") is not None and it.get("unit_rate") is not None:
        return it["qty"] * it["unit_rate"]
    return None


def compare_items(prev: list[dict], new: list[dict]) -> dict[str, Any]:
    idx: list[dict[tuple, list[int]]] = [defaultdict(list) for _ in range(3)]
    for i, it in enumerate(prev):
        for level, k in enumerate(_keys(it)):
            idx[level][k].append(i)
    used: set[int] = set()
    added, modified, unchanged = [], [], 0
    for it in new:
        match = None
        for level, k in enumerate(_keys(it)):
            for i in idx[level].get(k, []):
                if i not in used:
                    match = i
                    break
            if match is not None:
                break
        if match is None:
            v = _val(it)
            added.append({"new": _brief(it), "cost_impact": v})
            continue
        used.add(match)
        p = prev[match]
        changes = {}
        for f in ("qty", "unit_rate", "amount", "unit", "direct_cost"):
            a, b = p.get(f), it.get(f)
            if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                if abs(a - b) > 1e-6 * max(1, abs(a)):
                    changes[f] = {"from": a, "to": b, "delta": b - a,
                                  "pct": ((b - a) / a * 100) if a else None}
            elif (a or None) != (b or None):
                changes[f] = {"from": a, "to": b}
        if changes:
            pv, nv = _val(p), _val(it)
            modified.append({"previous": _brief(p), "new": _brief(it), "changes": changes,
                             "qty_changed": "qty" in changes, "rate_changed": "unit_rate" in changes,
                             "cost_impact": (nv or 0) - (pv or 0) if (pv is not None or nv is not None) else None})
        else:
            unchanged += 1
    deleted = [{"previous": _brief(p), "cost_impact": -(_val(p) or 0) if _val(p) is not None else None}
               for i, p in enumerate(prev) if i not in used]
    prev_total = sum(_val(p) or 0 for p in prev)
    new_total = sum(_val(n) or 0 for n in new)
    imp = lambda rows: sum(r["cost_impact"] or 0 for r in rows)  # noqa: E731
    return {
        "summary": {
            "previous_items": len(prev), "new_items": len(new),
            "added": len(added), "deleted": len(deleted), "modified": len(modified), "unchanged": unchanged,
            "qty_changes": sum(1 for m in modified if m["qty_changed"]),
            "rate_changes": sum(1 for m in modified if m["rate_changed"]),
            "previous_total": prev_total, "new_total": new_total,
            "variation": new_total - prev_total,
            "variation_pct": ((new_total - prev_total) / prev_total * 100) if prev_total else None,
            "impact_added": imp(added), "impact_deleted": imp(deleted), "impact_modified": imp(modified),
        },
        "added": added, "deleted": deleted, "modified": modified,
    }


def compare_cost_lines(prev: list[dict], new: list[dict]) -> list[dict]:
    pm = {c["key"]: c for c in prev}
    out = []
    for c in new:
        p = pm.pop(c["key"], None)
        if p is None:
            out.append({"key": c["key"], "label": c["label"], "status": "added", "from": None, "to": c.get("selling")})
        elif (p.get("selling") or 0) != (c.get("selling") or 0) or (p.get("direct_cost") or 0) != (c.get("direct_cost") or 0):
            out.append({"key": c["key"], "label": c["label"], "status": "modified",
                        "from": p.get("selling"), "to": c.get("selling"),
                        "direct_from": p.get("direct_cost"), "direct_to": c.get("direct_cost")})
    for k, p in pm.items():
        out.append({"key": k, "label": p["label"], "status": "deleted", "from": p.get("selling"), "to": None})
    return out


def _brief(it: dict) -> dict:
    return {k: it.get(k) for k in ("id", "source_ref", "building", "discipline", "item_code", "description",
                                   "unit", "qty", "unit_rate", "amount")}
