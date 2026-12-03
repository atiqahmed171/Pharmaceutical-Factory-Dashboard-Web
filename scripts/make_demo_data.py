#!/usr/bin/env python3
"""Create a fictional demo dataset from public/data/dashboard-data.json.

All money values, quantities, man-hours, areas, mark-up rates, durations and names are changed:
- each bill gets its own random quantity and unit-rate factor (consistent across its items and
  tender adjustments, so the dashboard still reconciles);
- overhead / profit percentages are replaced with sample rates and selling prices recomputed;
- company, client, project, consultant, location and manufacturer / supplier names are replaced
  with fictional ones; the logo is removed.

Usage: python3 scripts/make_demo_data.py [--seed 7] [--out demo/data/dashboard-data.json]
"""
from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Sample overhead / profit rates (fictional)
RATES = {"contingency": 0.025, "siteEstablishment": 0.035, "siteOverhead": 0.04, "officeOverhead": 0.08, "profit": 0.12}
RATES["indirectTotal"] = RATES["contingency"] + RATES["siteEstablishment"] + RATES["siteOverhead"] + RATES["officeOverhead"]
MARKUP = (1 + RATES["indirectTotal"]) * (1 + RATES["profit"])

NAMES = [
    "Arvenco", "Belmora", "Calderix", "Dunmore", "Elvanta", "Ferrolux", "Granvik", "Halvern", "Istrona", "Jorvale",
    "Kestrel Tech", "Lumora", "Marlowe", "Nordwell", "Orvanta", "Pelleron", "Quintar", "Rosswood", "Sterling Grid",
    "Torvane", "Ulvenor", "Valtrix", "Westholm", "Xandor", "Yarrow", "Zentora", "Altamira", "Brightfield", "Corvane",
    "Delmont", "Everline", "Fenwick", "Glenrock", "Hartwell", "Ironvale", "Juniper", "Kingsley", "Larchmont", "Meridian",
    "Northgate", "Oakridge", "Pinecrest", "Queensbury", "Redstone", "Silverton", "Thornbury", "Upland", "Vantage",
    "Whitmore", "Ashford", "Brookline", "Carrow", "Dalston", "Eastmere", "Foxley", "Gresham", "Holloway", "Inverly",
    "Kelvin Works", "Lindgren", "Morland", "Newbury", "Ormond", "Prescott", "Radley", "Sandown", "Tamworth", "Verity",
    "Wexford", "Yardley", "Abbotsford", "Bramwell", "Cresswell", "Denholm", "Elmhurst", "Farrow", "Goodwin", "Harlow",
    "Kirkby", "Lockwood", "Milbrook", "Netherby", "Oldfield", "Penrose", "Ravensworth", "Stanmore", "Tilbury", "Wolcott",
    "Ainsley", "Blackwood", "Coniston", "Draycott", "Edgeworth", "Fairhaven", "Greystoke", "Hawthorne", "Kenwood",
    "Langford", "Marston", "Norcross", "Overton", "Pembury", "Rushmore", "Shelby", "Treloar", "Warrington", "Ellison",
]

FIXED = [
    (r"شركة اقوات للصناعات الغذائية", "Sample Client Co."),
    (r"AQUAT\s+FOOD\s+INDUSTRIAL\s+COMPANY|AQUAT\s+COMPANY|AQUAT\s+Food\s+Industrial\s+Company", "Sample Client Co."),
    (r"Al[\s-]*Ramsat( Contracting( Co\.?| Company)?)?|ALRAMSAT( CONTRACTING CO\.?)?", "Sample Contractor"),
    (r"Talal Yahya Ashgan[^,;)]*", "Sample Consultants"),
    (r"TYA\s*&\s*Associates|TYA & ASSOCIATES", "Sample PM Consultants"),
    (r"(?i)aquat", "Client"),
    (r"MODON", "Industrial Authority"),
    (r"Makkah|MAKKAH|Mecca", "Sample City"),
    (r"\b2132\b", "100"),
    (r"AR-A1-010", "SITE-PLAN-01"),
]


def brand_tokens(data):
    toks = set()
    for p in data["submissionPlans"]["items"]:
        toks.update(p["manufacturers"])
        toks.update(re.split(r"\s*/\s*", p["supplier"]))
        toks.update(re.split(r"[/,]", p["manufacturerText"]))
    for s in data["specifiedBrands"]:
        for t in re.split(r"[,;/()\n]| or | and |&|\bwith\b", s["manufacturersText"]):
            toks.add(t)
    for b in data["brandComparison"]:
        toks.update(m["manufacturer"] for m in b["manufacturerResults"])
    # common brand names found in BOQ descriptions / price tags
    toks.update(["Hyundai", "Kone", "OTIS", "Ideal Standard", "ROCA", "National Lighting", "GROHE", "Hormann", "Horman",
                 "Crawford", "Sika", "Hilti", "AGM", "Schneider", "EAE Elektrik", "LEGRAND", "Gersan", "ABB", "Siemens"])
    out = set()
    stop = {"usa", "uk", "india", "italy", "germany", "japan", "europe", "denmark", "belgium", "ksa", "not stated in plan",
            "made in italy", "made in italy pipes", "approved equal", "equal", "or", "and", "the", "type", "pipes", "ul", "fm",
            "for", "all", "as per", "customized", "concrete", "steel", "valves", "pump", "system", "us", "na"}
    for t in toks:
        t = re.sub(r"\s+", " ", t or "").strip(" .-:")
        t = re.sub(r"\b(USA|UK|INDIA|Italy|Germany|Japan|Europe|Denmark|Belgium|KSA|Ukraine|Canada|Poland|Austria|Singapore|Taiwan)\b.*$", "", t, flags=re.I).strip(" .-:(")
        if len(t) < 2 or t.lower() in stop or len(t) > 40 or re.search(r"\d{2,}", t):
            continue
        if re.search(r"\b(as per|specification|components|cable|switches|racks|grade|seamless|customized|covers|ladder|tape)\b", t, re.I):
            continue
        out.add(t)
    return sorted(out, key=len, reverse=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--src", default=str(ROOT / "public" / "data" / "dashboard-data.json"))
    ap.add_argument("--out", default=str(ROOT / "demo" / "data" / "dashboard-data.json"))
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    d = json.loads(Path(a.src).read_text())

    # ---------------- per-bill factors
    keys = [b["key"] for b in d["costBreakdown"]["bills"]]
    qf = {k: rnd.uniform(0.65, 1.35) for k in keys}     # quantity factor
    rf = {k: rnd.uniform(0.55, 0.85) for k in keys}     # unit-rate factor (on direct rates): sample rates well below the real ones
    jit = {}

    def jitter(it):
        key = (it["bill"], it.get("row"))
        if key not in jit:
            jit[key] = rnd.uniform(0.88, 1.12)
        return jit[key]
    rr = lambda v, n=2: None if v is None else round(v, n)  # noqa: E731

    def scale_item(it):
        k = it["bill"]
        q, r = qf[k], rf[k] * jitter(it)
        for fld in ("qty", "tadQty"):
            if it.get(fld) is not None:
                it[fld] = rr(it[fld] * q, 2)
        if it.get("directRate") is not None:
            it["directRate"] = rr(it["directRate"] * r)
        for fld in ("direct", "tadDirect"):
            if it.get(fld) is not None:
                it[fld] = rr(it[fld] * q * r)
        if it.get("rate") is not None:
            it["rate"] = rr(it["directRate"] * MARKUP) if it.get("directRate") is not None else rr(it["rate"] * r * MARKUP / 1.547)
        if it.get("tadRate") is not None:
            it["tadRate"] = it["rate"]
        if it.get("amount") is not None:
            it["amount"] = rr(it["direct"] * MARKUP) if it.get("direct") is not None else rr(it["amount"] * q * r * MARKUP / 1.547)
        if it.get("tadAmount") is not None:
            it["tadAmount"] = rr(it["tadDirect"] * MARKUP) if it.get("tadDirect") is not None else rr(it["tadAmount"] * q * r * MARKUP / 1.547)

    for it in d["items"]:
        scale_item(it)
    for it in d["tadUnmatched"]:
        scale_item(it)
        if it.get("amount") is not None and it.get("direct") is not None:
            it["amount"] = rr(it["direct"] * MARKUP)

    # ---------------- bills recomputed from items where items reconcile, else scaled
    by_bill = {}
    for it in d["items"]:
        by_bill.setdefault(it["bill"], []).append(it)
    cb = d["costBreakdown"]
    for b in cb["bills"]:
        k = b["key"]
        f = qf[k] * rf[k]
        its = by_bill.get(k, [])
        item_direct = sum(i["direct"] or 0 for i in its)
        orig_ratio = None
        recon = next((r for r in d["reconciliation"] if r["bill"] == k), None)
        if recon and recon["costBreakdownDirect"] and recon["itemDirect"]:
            orig_ratio = recon["costBreakdownDirect"] / recon["itemDirect"]
        direct = item_direct * orig_ratio if its and orig_ratio else (b["direct"] or 0) * f
        b["direct"] = rr(direct)
        b["contingency"] = rr(direct * RATES["contingency"])
        b["siteEstablishment"] = rr(direct * RATES["siteEstablishment"])
        b["siteOverhead"] = rr(direct * RATES["siteOverhead"])
        b["officeOverhead"] = rr(direct * RATES["officeOverhead"])
        b["indirect"] = rr(direct * RATES["indirectTotal"])
        b["directPlusIndirect"] = rr(direct * (1 + RATES["indirectTotal"]))
        b["profit"] = rr(b["directPlusIndirect"] * RATES["profit"])
        b["selling"] = rr(b["directPlusIndirect"] + b["profit"])
        b["markup"] = MARKUP - 1
        b["rccAmount"] = rr(b["rccAmount"] * f) if b.get("rccAmount") else b.get("rccAmount")
        b["rccDifference"] = rr(b["rccDifference"] * f) if b.get("rccDifference") else b.get("rccDifference")
        if b["manhours"] is not None:
            b["manhours"] = round(b["manhours"] * qf[k])
    for g in cb["rates"]:
        cb["rates"][g] = dict(RATES)
    s = cb["summary"]
    s["totalManhours"] = sum(b["manhours"] or 0 for b in cb["bills"])
    s["averageLabourRate"] = 22
    for key, split in s.get("costSplitColumns", {}).items():
        f = qf[key] * rf[key]
        for kk in split:
            split[kk] = rr((split[kk] or 0) * f, 0)
    for fld in ("labourCost", "materialCost", "equipmentCost", "subcontractCost"):
        nm = {"labourCost": "labour", "materialCost": "material", "equipmentCost": "equipment", "subcontractCost": "subcontract"}[fld]
        s[fld] = sum(v[nm] or 0 for v in s["costSplitColumns"].values())
    s["projectDuration"] = "14 MONTHS"
    s["builtUpArea"] = 14800.0
    gt = s["grandTotal"]
    gt["direct"] = sum(b["direct"] for b in cb["bills"])
    gt["indirect"] = sum(b["indirect"] for b in cb["bills"])
    gt["profit"] = sum(b["profit"] for b in cb["bills"])
    gt["selling"] = sum(b["selling"] for b in cb["bills"])
    gt["markup"] = MARKUP - 1
    gt["rateSellingPerM2"] = round(gt["selling"] / s["builtUpArea"], 2)

    # ---------------- summaries & reconciliation
    tad_by_bill = {}
    for it in d["items"]:
        if it.get("tadAmount") is not None:
            tad_by_bill[it["bill"]] = tad_by_bill.get(it["bill"], 0) + it["tadAmount"]
    for t in d["tadUnmatched"]:
        tad_by_bill[t["bill"]] = tad_by_bill.get(t["bill"], 0) + (t["amount"] or 0)
    for k in list(d["tadSummary"]["byBill"]):
        d["tadSummary"]["byBill"][k] = rr(tad_by_bill.get(k, 0))
    d["tadSummary"]["total"] = rr(sum(v or 0 for v in d["tadSummary"]["byBill"].values()))
    bills = {b["key"]: b for b in cb["bills"]}
    for k, v in list(d["billSummary"].items()):
        # keep the demo's two summary-sheet errors so the data-review features still show something
        d["billSummary"][k] = None if v is None else (0.0 if v == 0 else bills[k]["selling"])
    for r in d["reconciliation"]:
        its = by_bill.get(r["bill"], [])
        r["itemSelling"] = rr(sum(i["amount"] or 0 for i in its))
        r["itemDirect"] = rr(sum(i["direct"] or 0 for i in its))
        r["costBreakdownSelling"] = bills[r["bill"]]["selling"]
        r["costBreakdownDirect"] = bills[r["bill"]]["direct"]
        r["billSummarySelling"] = d["billSummary"].get(r["bill"])
        if r["tadSummarySelling"] is not None:
            r["tadSummarySelling"] = d["tadSummary"]["byBill"].get(r["bill"])
            r["tadItemSelling"] = r["tadSummarySelling"]

    # ---------------- programme, site, VE
    d["programme"]["specifiedDays"] = 400
    d["programme"]["specifiedSource"] = "Sample brief (400 days)"
    d["programme"]["estimatedText"] = "14 MONTHS"
    d["programme"]["estimatedSource"] = "Sample cost breakdown (PROJECT DURATION)"
    site = d["site"]
    af = 1.12
    site["totalLotArea"] = round(site["totalLotArea"] * af, 2)
    for x in site["landUse"]:
        x["area"] = round(x["area"] * af * rnd.uniform(0.9, 1.1), 2)
    tot = sum(x["area"] for x in site["landUse"])
    site["totalLotArea"] = round(tot, 2)
    for x in site["landUse"]:
        x["pct"] = round(x["area"] * 100 / tot, 2)
    site["builtUpArea"] = site["landUse"][0]["area"]
    for x in site["functionalAreas"]:
        x["area"] = round(x["area"] * af * rnd.uniform(0.9, 1.1), 2)
        x["pctOfBuilt"] = round(x["area"] * 100 / site["builtUpArea"], 2)
    site["setbacks"] = {k: {"length": round(v["length"] * 1.05, 2), "setback": round(v["setback"] * 0.9, 2)} for k, v in site["setbacks"].items()}
    site["source"] = "SITE-PLAN-01 - Master Site Plan, Land Utility Schedule (sample)"
    item_by_id = {i["id"]: i for i in d["items"]}
    for v in d["valueEngineering"]:
        sel = [item_by_id[i] for i in v["linkedItems"] if i in item_by_id]
        v["valueAtStake"] = rr(sum(i["amount"] or 0 for i in sel)) if sel else None
        v["directAtStake"] = rr(sum(i["direct"] or 0 for i in sel)) if sel else None

    fill_gaps(d, rnd, MARKUP)

    # ---------------- names
    d["project"] = {
        "name": "Sample Pharmaceutical Plant",
        "client": "Sample Client Co.",
        "location": "Industrial City, Sample Region",
        "mainContractor": "Sample Contractor",
        "projectManagement": "Sample PM Consultants",
        "consultant": "Sample Consultants",
        "tenderDate": "JAN 2026",
        "contractType": "Remeasured",
        "currency": "SAR",
        "logo": None,
        "demo": "All figures, names, brands and areas on this page are fictional sample data.",
    }
    tokens = brand_tokens(d)
    names = NAMES[:]
    rnd.shuffle(names)
    bmap = {}
    for i, t in enumerate(tokens):
        suffix = ["", " Systems", " Industries", " Group", " Technik", " Works"][min(i // len(names), 5)]
        bmap[t.lower()] = names[i % len(names)] + suffix
    brand_re = re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(t) for t in tokens) + r")(?![A-Za-z])", re.I)

    def clean(sv: str) -> str:
        for pat, rep in FIXED:
            sv = re.sub(pat, rep, sv)
        return brand_re.sub(lambda m: bmap.get(m.group(1).lower(), m.group(1)), sv)

    def scale_sar(sv: str) -> str:
        return re.sub(r"SAR ([\d,]+)", lambda m: "SAR " + f"{int(int(m.group(1).replace(',', '')) * 0.8):,}", sv)

    for fl in d["dataFlags"]:
        fl["detail"] = scale_sar(fl["detail"]).replace("16,656", "14,800")
        fl["detail"] = re.sub(r"6,616\.23", f"{site['builtUpArea']:,.2f}", fl["detail"])

    def walk(o, key=None):
        if isinstance(o, dict):
            return {k: (v if k in ("id", "bill", "key", "ref", "building") else walk(v, k)) for k, v in o.items()}
        if isinstance(o, list):
            return [walk(x, key) for x in o]
        if isinstance(o, str):
            return clean(o)
        return o

    proj = d.pop("project")
    d = walk(d)
    d["project"] = proj
    d["sources"] = [{"file": "Sample data", "used": "All figures, names and brands on this page are fictional, generated for demonstration."}]
    d["generatedAt"] = d["generatedAt"]
    d["downloads"] = [
        {"kind": "video", "title": "Dashboard walkthrough", "file": "media/dashboard-walkthrough.mp4", "note": "3.5 min guided tour of every tab, including editing, with narration and captions"},
        {"kind": "pdf", "title": "Dashboard (visual)", "file": "media/sample-dashboard-visual.pdf", "note": "8 pages, one per tab, as shown on screen"},
        {"kind": "pdf", "title": "Full report", "file": "media/sample-dashboard-full-report.pdf", "note": "33 pages, landscape A4, every table in full"},
    ]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    # leak check
    txt = out.read_text()
    for w in ["AQUAT", "Aquat", "Makkah", "MAKKAH", "Ramsat", "RAMSAT", "MODON", "اقوات", "Talal", "TYA "]:
        if w in txt:
            print("WARNING: still contains", w, txt.count(w))
    print(f"Wrote {out} - selling SAR {gt['selling']:,.0f}, {len(tokens)} brand names replaced")



def fill_gaps(d, rnd, markup):
    """Replace every 'data unavailable' gap with invented sample values."""
    rr = lambda v, n=2: None if v is None else round(v, n)  # noqa: E731
    cb = d["costBreakdown"]
    s = cb["summary"]
    # man-hours for bills without them (mainly mechanical): labour share of direct cost / labour rate
    for b in cb["bills"]:
        if b["manhours"] is None:
            b["manhours"] = round((b["direct"] or 0) * rnd.uniform(0.09, 0.13) / s["averageLabourRate"])
    s["totalManhours"] = sum(b["manhours"] or 0 for b in cb["bills"])
    # programme
    d["programme"]["anticipatedStart"] = "2026-03-01"
    s["anticipatedStart"] = "2026-03-01"
    # project details
    site = d["site"]
    site["offices"] = 26
    site["floorsByBuilding"] = {
        "B01": ["Ground Floor", "Mezzanine"], "B02": ["Ground Floor", "First Floor"], "B03": ["Ground Floor"],
        "B04": ["Ground Floor"], "B05": ["Ground Floor"], "B06": ["Ground Floor"], "B07": ["Ground Floor"],
    }
    admin = next((x["area"] for x in site["functionalAreas"] if x["name"].lower().startswith("admin")), 0)
    s["builtUpArea"] = round(site["builtUpArea"] + admin + 650, 0)
    s["grandTotal"]["rateSellingPerM2"] = round(s["grandTotal"]["selling"] / s["builtUpArea"], 2)
    # floors on every item
    for it in d["items"] + d["tadUnmatched"]:
        fl = site["floorsByBuilding"].get(it["building"])
        if fl:
            it["floor"] = it.get("floor") if it.get("floor") in fl else rnd.choice(fl)
        elif it["building"] == "SITE":
            it["floor"] = "External works"
        else:
            it["floor"] = "Multiple floors"
    # tender adjustments for bills that had none
    bills = {b["key"]: b for b in cb["bills"]}
    for k, b in bills.items():
        if k in d["tadSummary"]["byBill"]:
            continue
        tot = 0.0
        for it in (i for i in d["items"] if i["bill"] == k):
            if it.get("qty") and it.get("directRate") and rnd.random() < 0.4:
                dq = round(it["qty"] * rnd.choice([-1, -1, 1]) * rnd.uniform(0.05, 0.25), 2)
                it["tadQty"] = dq
                it["tadDirect"] = rr(dq * it["directRate"])
                it["tadRate"] = it["rate"]
                it["tadAmount"] = rr(it["tadDirect"] * markup)
                it["hasTad"] = True
                tot += it["tadAmount"]
        d["tadSummary"]["byBill"][k] = rr(tot)
    d["tadSummary"]["total"] = rr(sum(v or 0 for v in d["tadSummary"]["byBill"].values()))
    for r in d["reconciliation"]:
        r["tadSummarySelling"] = r["tadItemSelling"] = d["tadSummary"]["byBill"].get(r["bill"])
    # summary sheet errors fixed
    for k in d["billSummary"]:
        d["billSummary"][k] = bills[k]["selling"]
        r = next((x for x in d["reconciliation"] if x["bill"] == k), None)
        if r:
            r["billSummarySelling"] = bills[k]["selling"]
    # submission plans: statuses, dates, need dates
    need = {"MV": (110, 160), "Power": (140, 220), "Low current": (210, 300), "Lighting": (200, 280), "Containment": (60, 120),
            "Earthing": (40, 90), "Hvac": (150, 240), "Plumbing": (90, 250), "Fire Fighting": (170, 260)}
    for p in d["submissionPlans"]["items"]:
        lo, hi = need.get(p["system"], (150, 280))
        p["requiredOnSiteDay"] = rnd.randint(lo, hi)
        p["approvalStatus"] = rnd.choices(["A", "B", "C", "P"], [3, 3, 1, 3])[0]
        p["submissionPlanned"] = f"2026-03-{rnd.randint(5, 28):02d}"
        if p["leadMaxWeeks"] is None:
            p["leadMinWeeks"], p["leadMaxWeeks"], p["leadTimeText"] = 4, 6, "4-6 weeks"
    # brands: fill rows without a preferred list
    for b in d["brandComparison"]:
        if b["status"] == "No specified list":
            first = b["manufacturerResults"][0]["manufacturer"] if b["manufacturerResults"] else "Brightfield"
            b["specified"] = f"{first}, Brightfield Industries"
            b["specifiedItems"] = [b["material"].title()]
            for m in b["manufacturerResults"]:
                m["status"] = "Compliant" if m["manufacturer"] == first else "Deviation"
            b["status"] = "Compliant" if all(m["status"] == "Compliant" for m in b["manufacturerResults"]) else "Partial - alternative proposed"
            b["approval"] = "Standard material submittal" if b["status"] == "Compliant" else "Approval required only if the non-listed alternative is selected"
    # civil / architectural submittals (sample)
    civil = [s_ for s_ in d["specifiedBrands"] if s_["category"].startswith("Civil")][:14]
    struct_words = ("steel", "concrete", "block", "masonry", "reinforcement", "slab", "curb", "interlock")
    pool = ["Brightfield", "Oakridge Works", "Harlow Group", "Pinecrest", "Northgate", "Silverton", "Redstone"]
    for i, sp in enumerate(civil, 1):
        listed = [t.strip() for t in re.split(r"[,;]", sp["manufacturersText"]) if t.strip()][:1] or ["Brightfield"]
        kind = rnd.choices(["Compliant", "Partial", "Deviation"], [5, 3, 2])[0]
        alt = rnd.choice(pool)
        props = listed if kind == "Compliant" else (listed + [alt] if kind == "Partial" else [alt])
        disc = "Civil & Structural" if any(w in sp["material"].lower() for w in struct_words) else "Architectural"
        ref = f"CA.{i:02d}"
        lo = rnd.choice([2, 3, 4, 6, 8, 10])
        hi = lo + rnd.choice([1, 2, 2, 4])
        d["submissionPlans"]["items"].append({
            "ref": ref, "submittalNo": ref, "discipline": disc, "system": "Civil works" if disc.startswith("Civil") else "Finishes",
            "material": sp["material"], "manufacturers": props, "manufacturerText": " / ".join(props), "supplier": " / ".join(props),
            "asSpecified": "YES" if kind == "Compliant" else "NO", "longShort": "LONG" if hi >= 8 else "SHORT",
            "leadTimeText": f"{lo}-{hi} weeks", "leadMinWeeks": lo, "leadMaxWeeks": hi,
            "submissionPlanned": f"2026-03-{rnd.randint(5, 28):02d}", "approvalStatus": rnd.choices(["A", "B", "C", "P"], [3, 3, 1, 3])[0],
            "source": "Sample civil & architectural submission plan", "requiredOnSiteDay": rnd.randint(30, 300),
        })
        status = {"Compliant": "Compliant", "Partial": "Partial - alternative proposed", "Deviation": "Deviation"}[kind]
        d["brandComparison"].append({
            "ref": ref, "discipline": disc, "system": "Civil works" if disc.startswith("Civil") else "Finishes", "material": sp["material"],
            "specifiedItems": [sp["material"]], "specified": sp["manufacturersText"], "proposed": " / ".join(props),
            "supplier": " / ".join(props),
            "manufacturerResults": [{"manufacturer": m, "status": "Compliant" if m in listed else "Deviation", "chineseOrigin": False} for m in props],
            "status": status,
            "approval": {"Compliant": "Standard material submittal", "Partial": "Approval required only if the non-listed alternative is selected",
                         "Deviation": "Consultant approval required - no proposed brand is on the preferred list"}[kind],
            "planSaysAsSpecified": "YES" if kind == "Compliant" else "NO", "source": "Sample civil & architectural submission plan",
            "leadTimeText": f"{lo}-{hi} weeks",
        })
    # need-on-site day never earlier than lead time + 10 days after start
    for p in d["submissionPlans"]["items"]:
        p["requiredOnSiteDay"] = max(p["requiredOnSiteDay"], round((p["leadMaxWeeks"] or 0) * 7) + rnd.randint(10, 45))
    # risk cost impacts that were not in the sources
    sell = s["grandTotal"]["selling"]
    d["riskImpacts"] = {
        "T-EX-5": {"value": rr(sell * 0.018, 0), "basis": "Sample estimate of the excluded solar PV system"},
        "T-EX-6": {"value": rr(sell * 0.0045, 0), "basis": "Sample estimate of the excluded public address system"},
        "T-EX-8": {"value": rr(sell * 0.0075, 0), "basis": "Sample estimate of the excluded busway system"},
        "T-05": {"value": rr(sell * 0.011, 0), "basis": "Sample estimate: price gap if listed brands are required"},
        "K-01": {"value": rr(sell * 0.006, 0), "basis": "Sample allowance for unpriced items"},
        "K-02": {"value": rr(sell * 0.004, 0), "basis": "Sample prolongation cost for a 1-month start delay"},
        "K-03": {"value": rr(sell * 0.005, 0), "basis": "Sample cost of a 3-week procurement delay"},
        "K-04": {"value": rr(sell * 0.007, 0), "basis": "Sample price exposure if dearer listed brands are chosen"},
        "K-05": {"value": rr(sell * 0.003, 0), "basis": "Sample labour planning contingency"},
        "C-03": {"value": 0, "basis": "No cost impact; benchmarking only"},
    }
    # value engineering savings
    for v in d["valueEngineering"]:
        pct = rnd.uniform(0.04, 0.15)
        base = v["valueAtStake"] or sell * 0.003
        v["estimatedSaving"] = rr(base * pct, 0)
        v["savingBasis"] = f"Sample estimate: {pct * 100:.0f}% of the affected BOQ value"
    d["dataFlags"] = []


if __name__ == "__main__":
    main()
