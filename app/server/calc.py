"""Dashboard calculations.  Everything is computed on request from *approved, current* records, so every
figure updates as soon as approved data changes.

Formulas
  Direct Cost        = Material + Labour + Equipment + Subcontract (when the split is given)
  Selling Cost       = Direct Cost + Overhead + Profit
  Profit Margin (%)  = Profit / Selling Cost x 100
  Overhead (%)       = Overhead / Direct Cost x 100
  Cost Variation (%) = (Revised Cost - Previous Cost) / Previous Cost x 100   (see compare.py)
  Manhour Total      = sum of discipline man-hours
  Duration Variance  = Estimated Required Days - Contractual Days
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import CostLine, Document, Item, Milestone, Project
from .disciplines import DISCIPLINES

COST_DOC_TYPES = {"tender_workbook", "boq", "revised_boq", "cost_estimate"}
MONEY = ("material", "labour", "equipment", "subcontract", "direct_cost", "overhead", "profit", "selling", "manhours")


@dataclass
class Filters:
    plot: Optional[str] = None
    building: Optional[str] = None
    discipline: Optional[str] = None
    division: Optional[str] = None
    doc_type: Optional[str] = None
    cost_category: Optional[str] = None   # material | labour | equipment | subcontract | overhead | profit

    def match(self, rec: dict) -> bool:
        for f in ("plot", "building", "discipline", "division", "doc_type"):
            want = getattr(self, f)
            if want:
                have = rec.get(f) or "Unassigned"
                if have != want:
                    return False
        return True


def active_documents(db: Session, project_id: int) -> list[Document]:
    return list(db.scalars(select(Document).where(Document.project_id == project_id,
                                                  Document.status == "approved")).all())


def _line_rec(c: CostLine, doc: Document) -> dict:
    r = {f: getattr(c, f) for f in MONEY}
    r.update(key=c.key, label=c.label, plot=c.plot, building=c.building, discipline=c.discipline or "Other Disciplines",
             division=c.division, doc_type=doc.doc_type, document_id=doc.id, document=doc.title, basis=c.basis,
             derived=False)
    return r


def _derive_lines(items: list[Item], doc: Document, project: Project) -> tuple[list[dict], list[str]]:
    """Cost lines for an approved cost document that has priced items but no summary lines."""
    groups: dict[tuple, list[Item]] = defaultdict(list)
    for it in items:
        groups[(it.discipline or "Other Disciplines", it.building, it.plot, it.division)].append(it)
    out, notes = [], []
    for (disc, bldg, plot, div), its in groups.items():
        rec: dict[str, Any] = {f: None for f in MONEY}
        for f in ("material", "labour", "equipment", "subcontract", "direct_cost", "manhours"):
            vals = [getattr(i, f) for i in its if getattr(i, f) is not None]
            rec[f] = sum(vals) if vals else None
        amounts = [i.amount if i.amount is not None else (i.qty * i.unit_rate if i.qty is not None and i.unit_rate is not None else None) for i in its]
        amounts = [a for a in amounts if a is not None]
        sell = sum(amounts) if amounts else None
        rec["selling"] = sell
        basis = "Derived from approved BOQ lines: selling = sum of line amounts"
        if rec["direct_cost"] is not None and sell is not None:
            markup = sell - rec["direct_cost"]
            if project.overhead_pct is not None:
                rec["overhead"] = rec["direct_cost"] * project.overhead_pct / 100
                rec["profit"] = markup - rec["overhead"]
                basis += "; overhead at the project overhead % on direct cost, profit = remainder"
            else:
                notes.append(f"{doc.title}: overhead/profit split unknown for {disc} (set the project overhead %).")
        elif sell is not None:
            notes.append(f"{doc.title}: direct cost not given for {disc}{' / ' + bldg if bldg else ''}; "
                         f"overhead and profit cannot be calculated.")
        rec.update(key=f"derived:{doc.id}:{disc}:{bldg}:{div}", label=f"{div or disc}{' - ' + bldg if bldg else ''}",
                   plot=plot, building=bldg, discipline=disc, division=div, doc_type=doc.doc_type,
                   document_id=doc.id, document=doc.title, basis=basis, derived=True)
        out.append(rec)
    return out, notes


def gather(db: Session, project: Project) -> tuple[list[dict], list[dict], list[str], list[Document]]:
    """Return (cost_lines, items, notes, active_docs) for approved current documents."""
    docs = active_documents(db, project.id)
    by_id = {d.id: d for d in docs}
    lines, items, notes = [], [], []
    if not docs:
        return lines, items, notes, docs
    all_lines = db.scalars(select(CostLine).where(CostLine.document_id.in_(by_id.keys()))).all()
    all_items = db.scalars(select(Item).where(Item.document_id.in_(by_id.keys()))).all()
    lines_by_doc: dict[int, list[CostLine]] = defaultdict(list)
    for c in all_lines:
        lines_by_doc[c.document_id].append(c)
    items_by_doc: dict[int, list[Item]] = defaultdict(list)
    for i in all_items:
        items_by_doc[i.document_id].append(i)
    for d in docs:
        if d.doc_type in COST_DOC_TYPES:
            if lines_by_doc.get(d.id):
                lines.extend(_line_rec(c, d) for c in lines_by_doc[d.id])
            elif items_by_doc.get(d.id):
                derived, n = _derive_lines(items_by_doc[d.id], d, project)
                lines.extend(derived)
                notes.extend(n)
        for i in items_by_doc.get(d.id, []):
            items.append({
                "id": i.id, "document_id": d.id, "document": d.title, "doc_type": d.doc_type,
                "source_ref": i.source_ref, "plot": i.plot, "building": i.building, "floor": i.floor,
                "discipline": i.discipline or "Other Disciplines", "division": i.division, "section": i.section,
                "item_code": i.item_code, "description": i.description, "unit": i.unit, "qty": i.qty,
                "unit_rate": i.unit_rate, "amount": i.amount, "actual_qty": i.actual_qty,
                "actual_amount": i.actual_amount, "direct_cost": i.direct_cost, "manhours": i.manhours,
                "supplier": i.supplier, "brand": i.brand,
            })
    # overlapping cost documents
    cover: dict[tuple, set] = defaultdict(set)
    for l in lines:
        cover[(l["discipline"], l["building"])].add(l["document_id"])
    for (disc, b), ds in cover.items():
        if len(ds) > 1:
            names = ", ".join(by_id[x].title for x in ds)
            notes.append(f"Possible double counting: {disc}{' / ' + b if b else ''} is priced in more than one "
                         f"approved document ({names}). Mark one as a revision of the other or reject it.")
    return lines, items, notes, docs


def _sum(rows: list[dict], f: str) -> Optional[float]:
    vals = [r[f] for r in rows if r.get(f) is not None]
    return sum(vals) if vals else None


def _rollup(rows: list[dict], items: list[dict]) -> dict:
    out = {f: _sum(rows, f) for f in MONEY}
    d, s, o, p = out["direct_cost"], out["selling"], out["overhead"], out["profit"]
    out["overhead_pct"] = (o / d * 100) if o is not None and d else None
    out["profit_pct_of_cost"] = (p / (d + (o or 0)) * 100) if p is not None and d else None
    out["profit_margin_pct"] = (p / s * 100) if p is not None and s else None
    out["markup_pct"] = ((s - d) / d * 100) if s is not None and d else None
    out["boq_qty"] = _sum(items, "qty")
    out["item_count"] = len(items)
    units: dict[str, float] = defaultdict(float)
    for i in items:
        if i.get("qty") is not None:
            units[(i.get("unit") or "-").upper()] += i["qty"]
    out["qty_by_unit"] = dict(sorted(units.items(), key=lambda kv: -kv[1])[:6])
    out["lines"] = len(rows)
    return out


def dashboard(db: Session, project: Project, f: Filters) -> dict:
    lines, items, notes, docs = gather(db, project)
    cost_items = [i for i in items if i["doc_type"] in COST_DOC_TYPES]
    fl = [l for l in lines if f.match(l)]
    fi = [i for i in cost_items if f.match(i)]
    total = _rollup(fl, fi)

    def group(key: str, universe: Optional[list[str]] = None) -> list[dict]:
        keys = list(universe or []) + sorted({(r.get(key) or "Unassigned") for r in fl + fi} - set(universe or []))
        rows = []
        for k in keys:
            gl = [l for l in fl if (l.get(key) or "Unassigned") == k]
            gi = [i for i in fi if (i.get(key) or "Unassigned") == k]
            r = _rollup(gl, gi)
            r[key] = k
            r["share_pct"] = (r["selling"] / total["selling"] * 100) if r["selling"] and total["selling"] else None
            rows.append(r)
        return rows

    all_docs = db.scalars(select(Document).where(Document.project_id == project.id)).all()
    pending = sum(1 for d in all_docs if d.status in ("pending_review", "processing", "uploaded"))
    contractual = project.contractual_days
    estimated = project.estimated_days
    variance = (estimated - contractual) if estimated is not None and contractual is not None else None

    hours_day = project.hours_per_day
    manpower = []
    for r in group("discipline", DISCIPLINES):
        mh = r["manhours"]
        manpower.append({
            "discipline": r["discipline"], "manhours": mh,
            "avg_headcount": (mh / (estimated * hours_day)) if mh and estimated and hours_day else None,
        })

    category_totals = {k: total[k] for k in ("material", "labour", "equipment", "subcontract", "overhead", "profit")}
    flags = list(notes)
    if contractual is not None and not project.contractual_days_verified:
        flags.append(f"Contractual duration {contractual} days is from '{project.contractual_days_source}' and "
                     f"has not been verified against a contract document.")
    if estimated is None:
        flags.append("Estimated required duration is not available from approved documents.")
    if project.completion_pct is None:
        flags.append("Project completion status has not been reported (no progress data).")
    if hours_day is None:
        flags.append("Working hours per day not set: average manpower cannot be calculated.")
    unassigned = sum(1 for l in fl if not l.get("building"))
    if unassigned:
        flags.append(f"{unassigned} cost line(s) are not tied to a building (project-wide divisions); "
                     f"they show as 'Unassigned' in building views.")

    milestones = db.scalars(select(Milestone).where(Milestone.project_id == project.id)
                            .order_by(Milestone.planned_date)).all()
    return {
        "project_id": project.id,
        "filters": f.__dict__,
        "kpis": {
            "direct_cost": total["direct_cost"], "selling": total["selling"], "overhead": total["overhead"],
            "profit": total["profit"], "profit_margin_pct": total["profit_margin_pct"],
            "overhead_pct": total["overhead_pct"], "markup_pct": total["markup_pct"],
            "manhours": total["manhours"], "material": total["material"], "labour": total["labour"],
            "equipment": total["equipment"], "subcontract": total["subcontract"],
            "contractual_days": contractual, "estimated_days": estimated, "duration_variance_days": variance,
            "documents": len(all_docs), "approved_documents": len(docs), "pending_reviews": pending,
            "completion_pct": project.completion_pct, "budget": project.budget,
            "budget_variance": (total["selling"] - project.budget) if project.budget and total["selling"] else None,
            "item_count": total["item_count"],
        },
        "category_totals": category_totals,
        "by_discipline": group("discipline", DISCIPLINES),
        "by_building": group("building", sorted((project.buildings or {}).keys())),
        "by_plot": group("plot"),
        "by_division": group("division"),
        "programme": {
            "contractual_days": contractual, "contractual_source": project.contractual_days_source,
            "contractual_verified": project.contractual_days_verified,
            "estimated_days": estimated, "estimated_source": project.estimated_days_source,
            "variance_days": variance,
            "planned_start": project.planned_start, "planned_finish": project.planned_finish,
            "actual_start": project.actual_start, "actual_finish": project.actual_finish,
            "completion_pct": project.completion_pct, "hours_per_day": hours_day,
            "milestones": [{"id": m.id, "name": m.name, "discipline": m.discipline, "planned_date": m.planned_date,
                            "actual_date": m.actual_date, "critical": m.critical, "source_ref": m.source_ref,
                            "document_id": m.document_id,
                            "variance_days": (m.actual_date - m.planned_date).days if m.actual_date and m.planned_date else None}
                           for m in milestones],
            "manpower": manpower,
        },
        "flags": flags,
        "options": {
            "plots": sorted({r.get("plot") or "Unassigned" for r in lines + cost_items}),
            "buildings": sorted({r.get("building") or "Unassigned" for r in lines + cost_items}),
            "disciplines": DISCIPLINES,
            "divisions": sorted({r.get("division") or "Unassigned" for r in lines + cost_items}),
            "doc_types": sorted({d.doc_type for d in docs}),
            "cost_categories": ["material", "labour", "equipment", "subcontract", "overhead", "profit"],
        },
        "building_names": project.buildings or {},
    }


def _short(desc: Optional[str]) -> str:
    from .validate import norm
    d = desc or ""
    if " - " in d:
        d = d.rsplit(" - ", 1)[1]
    return norm(d)[:80]


def quantity_analysis(db: Session, project: Project, f: Filters) -> dict:
    """BOQ vs measured/adjusted quantities across approved documents."""
    from .validate import norm
    _, items, _, _ = gather(db, project)
    # rates from priced cost documents, used to value unpriced measured-quantity lines
    rate_ix: dict[tuple, tuple[float, str]] = {}
    for i in items:
        if i["doc_type"] in COST_DOC_TYPES and i.get("unit_rate"):
            d = _short(i["description"])
            rate_ix.setdefault((i.get("building"), d, norm(i.get("unit"))), (i["unit_rate"], i["document"]))
            rate_ix.setdefault((i.get("building"), d, ""), (i["unit_rate"], i["document"]))
    rows = []
    for i in items:
        if not f.match(i) or i.get("actual_qty") is None or i.get("qty") is None:
            continue
        dq = i["actual_qty"] - i["qty"]
        rate, rate_src = i.get("unit_rate"), None
        if rate is None:
            d = _short(i["description"])
            hit = rate_ix.get((i.get("building"), d, norm(i.get("unit")))) or rate_ix.get((i.get("building"), d, ""))
            if hit:
                rate, rate_src = hit[0], f"Rate from {hit[1]}"
        impact = (i["actual_amount"] - (i["amount"] or 0)) if i.get("actual_amount") is not None else (dq * rate if rate is not None else None)
        rows.append({**i, "qty_variance": dq, "qty_variance_pct": (dq / i["qty"] * 100) if i["qty"] else None,
                     "rate_used": rate, "rate_source": rate_src, "cost_impact": impact})
    add = [r for r in rows if r["qty_variance"] > 0]
    omit = [r for r in rows if r["qty_variance"] < 0]
    s = lambda rs: sum(r["cost_impact"] or 0 for r in rs)  # noqa: E731
    return {"rows": rows, "summary": {
        "compared": len(rows), "additions": len(add), "omissions": len(omit),
        "unchanged": len(rows) - len(add) - len(omit),
        "addition_value": s(add), "omission_value": s(omit), "net": s(rows),
        "unpriced": sum(1 for r in rows if r["cost_impact"] is None)}}
