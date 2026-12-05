"""AI insights & estimation analysis.

Two layers, both read-only on commercial data:
1. Rule-based checks that always run (rate outliers, duplicates, arithmetic, unpriced lines, quotation
   comparison, budget and programme variance, qualifications).
2. Claude analysis (when an API key is configured) over a compact project summary; every finding must cite
   item / document ids that exist, or it is dropped.
"""
from __future__ import annotations

import re
import statistics
import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .calc import COST_DOC_TYPES, Filters, dashboard, gather
from .db import Document, Insight, Item, Project, audit
from .extract import ai
from .validate import norm


def _ref(i: dict) -> dict:
    return {"document_id": i["document_id"], "item_id": i["id"], "source_ref": i.get("source_ref"),
            "text": f"{i.get('document')} {i.get('source_ref') or ''}: {(i.get('description') or '')[:120]}"}


_LOC = re.compile(r"\b(main|factory|admin(istration)?|refrigeration|refigeration|electrical|utility|secu?ir?ty|guard|"
                  r"site|external)\s*(building|bldg|buiding|room|entrance|works?)?\b|\bb0?\d\b|\band\b|"
                  r"\b(ground|first|second|roof)\s+floor\b", re.I)


def _label(desc: str) -> str:
    parts = (desc or "").split(" - ")
    d = parts[-1].strip()
    if len(d) < 25 and len(parts) > 1:
        d = f"{parts[-2].strip()[-50:]} - {d}"
    return d if len(d) <= 90 else d[:87] + "..."


def _short(desc: str) -> str:
    """Item identity without its location, so like items in different buildings group together."""
    return norm(_LOC.sub(" ", desc or ""))


def rule_insights(db: Session, project: Project) -> list[dict]:
    lines, items, notes, docs = gather(db, project)
    dash = dashboard(db, project, Filters())
    k = dash["kpis"]
    out: list[dict] = []
    cost_items = [i for i in items if i["doc_type"] in COST_DOC_TYPES]

    # 1. unit-rate outliers for like items
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for i in cost_items:
        if i.get("unit_rate") and i["unit_rate"] > 0 and len(_short(i["description"])) >= 8:
            groups[(_short(i["description"]), norm(i.get("unit")))].append(i)
    for (_, _), g in groups.items():
        if len(g) < 3:
            continue
        med = statistics.median(x["unit_rate"] for x in g)
        for x in g:
            ratio = x["unit_rate"] / med if med else 1
            if ratio >= 1.6 or ratio <= 0.6:
                hi = ratio >= 1.6
                impact = (x["unit_rate"] - med) * (x.get("qty") or 0)
                out.append({"category": "rate_anomaly", "severity": "high" if abs(impact) > 100_000 else "medium",
                            "title": f"Unusually {'high' if hi else 'low'} rate: {_label(x['description'])}"
                                     f"{' (' + x['building'] + ')' if x.get('building') else ''}",
                            "detail": f"Rate {x['unit_rate']:,.2f}/{x.get('unit') or ''} is {ratio:.1f}x the median "
                                      f"{med:,.2f} of {len(g)} like items in other locations. Difference x qty "
                                      f"{x.get('qty') or 0:,.2f} = {impact:,.0f}.",
                            "recommendation": "Check the rate build-up and the item specification against the "
                                              "like items; confirm or correct before final pricing.",
                            "discipline": x["discipline"], "cost_impact": impact, "references": [_ref(x)]})

    # 2. duplicates / arithmetic / unpriced / below cost on approved items
    issues_by_code: dict[str, list[dict]] = defaultdict(list)
    for it in db.scalars(select(Item).join(Document).where(Document.project_id == project.id,
                                                           Document.status == "approved")).all():
        for iss in it.issues or []:
            issues_by_code[iss.get("code")].append({"id": it.id, "document_id": it.document_id,
                                                    "source_ref": it.source_ref, "description": it.description,
                                                    "document": it.document.title, "discipline": it.discipline,
                                                    "amount": it.amount, "message": iss.get("message")})
    spec = {
        "duplicate": ("duplicate", "medium", "Possible duplicate BOQ lines",
                      "Confirm whether the repeated lines are separate scope; remove or merge duplicates."),
        "math_mismatch": ("commercial_risk", "high", "Arithmetic errors in approved BOQ lines",
                          "Correct qty x rate = amount before submission; arithmetic errors are a commercial risk."),
        "unpriced": ("missing_item", "medium", "Quantified lines without a rate",
                     "Price these lines or confirm they are included elsewhere."),
        "below_cost": ("commercial_risk", "high", "Lines priced below direct cost",
                       "Review the selling rate; these lines lose money."),
    }
    for code, (cat, sev, title, rec) in spec.items():
        rows = issues_by_code.get(code, [])
        if not rows:
            continue
        by_disc: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            by_disc[r["discipline"] or "Other Disciplines"].append(r)
        for disc, rs in by_disc.items():
            out.append({"category": cat, "severity": sev, "title": f"{title} - {disc} ({len(rs)})",
                        "detail": "; ".join(f"{r['source_ref']}: {r['message']}" for r in rs[:6]) +
                                  (" ..." if len(rs) > 6 else ""),
                        "recommendation": rec, "discipline": disc,
                        "cost_impact": sum(r["amount"] or 0 for r in rs) if code == "duplicate" else None,
                        "references": [{"document_id": r["document_id"], "item_id": r["id"],
                                        "source_ref": r["source_ref"],
                                        "text": f"{r['document']} {r['source_ref']}: {(r['description'] or '')[:100]}"}
                                       for r in rs[:25]]})

    # 3. quotation comparison against BOQ rates
    quotes = [i for i in items if i["doc_type"] == "quotation" and i.get("unit_rate")]
    ix: dict[str, list[dict]] = defaultdict(list)
    for i in cost_items:
        ix[_short(i["description"])].append(i)
    for q in quotes:
        matches = ix.get(_short(q["description"])) or []
        for m in matches[:1]:
            base = (m["direct_cost"] / m["qty"]) if m.get("direct_cost") and m.get("qty") else None
            if base:
                diff = (q["unit_rate"] - base) * (m.get("qty") or 0)
                out.append({"category": "quotation_comparison", "severity": "medium" if diff > 0 else "info",
                            "title": f"Quotation {q.get('supplier') or q['document']} vs estimate: {_label(q['description'])}",
                            "detail": f"Quoted rate {q['unit_rate']:,.2f} vs estimated direct rate {base:,.2f} "
                                      f"(qty {m.get('qty') or 0:,.2f}): {'over' if diff > 0 else 'saving'} {abs(diff):,.0f}.",
                            "recommendation": "Negotiate or compare with other suppliers." if diff > 0
                            else "Consider adopting this quotation; update the estimate after approval.",
                            "discipline": m["discipline"], "cost_impact": diff, "references": [_ref(q), _ref(m)]})

    # 4. budget and programme
    if k.get("budget") and k.get("selling") and k["selling"] > k["budget"]:
        out.append({"category": "budget_overrun", "severity": "high", "title": "Estimate exceeds budget",
                    "detail": f"Selling total {k['selling']:,.0f} exceeds budget {k['budget']:,.0f} by "
                              f"{k['selling'] - k['budget']:,.0f}.",
                    "recommendation": "Review value engineering options and scope.", "discipline": None,
                    "cost_impact": k["selling"] - k["budget"], "references": []})
    v = k.get("duration_variance_days")
    if v is not None and v > 0:
        out.append({"category": "programme_risk", "severity": "high",
                    "title": f"Estimated duration exceeds contractual duration by {v:,.0f} days",
                    "detail": f"Estimated {k['estimated_days']:,.0f} days vs contractual {k['contractual_days']} days.",
                    "recommendation": "Re-sequence or add resources; check liquidated damages exposure.",
                    "discipline": None, "cost_impact": None, "references": []})
    elif v is not None and v < 0:
        out.append({"category": "programme_risk", "severity": "medium",
                    "title": f"Priced duration is {abs(v):,.0f} days shorter than the contractual duration",
                    "detail": f"Estimated {k['estimated_days']:,.0f} days vs contractual {k['contractual_days']} days. "
                              f"Time-related preliminaries may be under-priced for the full contract period.",
                    "recommendation": "Confirm the programme basis and that time-related costs cover the contract period.",
                    "discipline": None, "cost_impact": None, "references": []})

    # 5. discipline risk: subcontract concentration and missing man-hours
    for r in dash["by_discipline"]:
        if r["direct_cost"] and r["subcontract"] and r["subcontract"] / r["direct_cost"] > 0.5:
            out.append({"category": "discipline_risk", "severity": "medium",
                        "title": f"{r['discipline']}: {r['subcontract'] / r['direct_cost'] * 100:.0f}% of direct cost is subcontracted",
                        "detail": f"Subcontract {r['subcontract']:,.0f} of direct {r['direct_cost']:,.0f}.",
                        "recommendation": "Secure firm subcontract quotations before award to cap price risk.",
                        "discipline": r["discipline"], "cost_impact": None, "references": []})
        if r["direct_cost"] and not r["manhours"]:
            out.append({"category": "discipline_risk", "severity": "low",
                        "title": f"{r['discipline']}: no man-hours in approved documents",
                        "detail": f"Direct cost {r['direct_cost']:,.0f} with no man-hour figure.",
                        "recommendation": "Upload a man-hour schedule for this discipline.",
                        "discipline": r["discipline"], "cost_impact": None, "references": []})

    # 6. qualifications / assumptions from documents
    for d in docs:
        pts = (d.extracted or {}).get("price_tags") or (d.extracted or {}).get("key_points") or []
        for p in pts[:15]:
            if any(w in p.lower() for w in ("exclud", "not included", "based on", "assum", "provision", "subject to")):
                out.append({"category": "qualification", "severity": "info", "title": p[:140],
                            "detail": p, "recommendation": "Confirm the qualification is acceptable to the client "
                                                           "and reflected in the contract.",
                            "discipline": None, "cost_impact": None,
                            "references": [{"document_id": d.id, "item_id": None, "source_ref": None,
                                            "text": d.title}]})
    for n in notes:
        out.append({"category": "commercial_risk", "severity": "medium", "title": n[:140], "detail": n,
                    "recommendation": "Resolve before relying on the totals.", "discipline": None,
                    "cost_impact": None, "references": []})
    for r in out:
        r["source"] = "rules"
    return out


def ai_insights(db: Session, project: Project, rule_rows: list[dict]) -> tuple[list[dict], str | None]:
    lines, items, notes, docs = gather(db, project)
    dash = dashboard(db, project, Filters())
    valid_items = {i["id"] for i in items}
    valid_docs = {d.id for d in docs}
    top = sorted(items, key=lambda i: -(i.get("amount") or 0))[:250]
    ctx = {
        "project": {"name": project.name, "currency": project.currency, "client": project.client},
        "kpis": dash["kpis"],
        "disciplines": [{k: r[k] for k in ("discipline", "direct_cost", "overhead", "profit", "selling", "manhours",
                                           "material", "labour", "equipment", "subcontract", "item_count")}
                        for r in dash["by_discipline"]],
        "buildings": [{k: r[k] for k in ("building", "direct_cost", "selling", "item_count")} for r in dash["by_building"]],
        "documents": [{"id": d.id, "title": d.title, "type": d.doc_type, "revision": d.revision_no,
                       "key_points": ((d.extracted or {}).get("price_tags") or (d.extracted or {}).get("key_points") or [])[:20]}
                      for d in docs],
        "top_items": [{k: i.get(k) for k in ("id", "document_id", "building", "discipline", "item_code",
                                             "description", "unit", "qty", "unit_rate", "amount", "direct_cost",
                                             "doc_type", "supplier")} | {"description": (i.get("description") or "")[:160]}
                      for i in top],
        "rule_findings": [{"category": r["category"], "title": r["title"],
                           "item_ids": [x["item_id"] for x in r["references"] if x.get("item_id")][:10]}
                          for r in rule_rows[:60]],
        "flags": dash["flags"],
    }
    res, err = ai.safe(ai.generate_insights, ctx)
    if not res:
        return [], err
    out = []
    for r in res:
        ids = [i for i in r.get("item_ids", []) if i in valid_items]
        dids = [d for d in r.get("document_ids", []) if d in valid_docs]
        if not ids and not dids:
            continue        # unsupported by evidence -> dropped
        item_map = {i["id"]: i for i in items}
        refs = [_ref(item_map[i]) for i in ids[:20]]
        refs += [{"document_id": d, "item_id": None, "source_ref": None,
                  "text": next((x.title for x in docs if x.id == d), "")} for d in dids if d not in {x["document_id"] for x in refs}]
        out.append({"category": r["category"], "severity": r["severity"], "title": r["title"][:400],
                    "detail": r["detail"], "recommendation": r["recommendation"], "discipline": r.get("discipline"),
                    "cost_impact": r.get("cost_impact"), "references": refs, "source": "ai"})
    return out, None


def run(db: Session, project: Project, user, use_ai: bool = True) -> dict:
    run_id = uuid.uuid4().hex[:12]
    rows = rule_insights(db, project)
    ai_err = None
    ai_rows: list[dict] = []
    if use_ai and ai.available():
        ai_rows, ai_err = ai_insights(db, project, rows)
    db.execute(delete(Insight).where(Insight.project_id == project.id, Insight.status == "open"))
    for r in rows + ai_rows:
        db.add(Insight(project_id=project.id, run_id=run_id, source=r["source"], category=r["category"],
                       severity=r["severity"], title=r["title"], detail=r["detail"],
                       recommendation=r.get("recommendation"), cost_impact=r.get("cost_impact"),
                       discipline=r.get("discipline"), references=r.get("references", [])))
    audit(db, user, "insights.run", project_id=project.id,
          detail={"run_id": run_id, "rules": len(rows), "ai": len(ai_rows), "ai_error": ai_err})
    db.commit()
    return {"run_id": run_id, "rules": len(rows), "ai": len(ai_rows), "ai_available": ai.available(),
            "ai_error": ai_err}


def as_dict(i: Insight) -> dict[str, Any]:
    return {c: getattr(i, c) for c in ("id", "run_id", "source", "category", "severity", "title", "detail",
                                       "recommendation", "cost_impact", "discipline", "references", "status",
                                       "created_at")}
