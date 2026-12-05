"""Canonical disciplines and keyword rules used to categorise extracted lines."""
from __future__ import annotations

import re
from typing import Optional

DISCIPLINES = [
    "Mechanical / HVAC",
    "Plumbing & Drainage",
    "Firefighting",
    "Electrical",
    "ELV",
    "Civil & Structural",
    "Architectural",
    "External Works",
    "Other Disciplines",
]

_RULES: list[tuple[str, re.Pattern]] = [
    ("Firefighting", re.compile(r"fire\s*(fight|protect|suppress|pump|hose|sprinkler)|sprinkler|fm-?200|deluge|"
                                r"fire hydrant|hose reel|landing valve", re.I)),
    ("ELV", re.compile(r"cctv|fire alarm|public address|access (door|control)|data system|structured cabling|"
                       r"turnstile|building management|\bbms\b|\belv\b|intercom|telephone|nurse call|\bmatv\b|"
                       r"\bsmatv\b|low current|security system", re.I)),
    ("Plumbing & Drainage", re.compile(r"plumb|drain|sanitary|water supply|soil|waste pipe|manhole|sewer|"
                                       r"water heater|lavatory|wc\b|pump room|irrigation|storm", re.I)),
    ("Mechanical / HVAC", re.compile(r"hvac|air condition|chiller|ahu\b|fcu\b|duct|ventilat|exhaust fan|"
                                     r"dehumid|compressed air|reverse osmosis|\bro\b|diesel|refrigerat|"
                                     r"split unit|package unit|vrf|mechanical", re.I)),
    ("Electrical", re.compile(r"electric|lighting|light fitting|cable|panel ?board|switchgear|transformer|"
                              r"generat|earthing|grounding|lightning|wiring|socket|capacitor|bus ?duct|"
                              r"\bmdb\b|\bsmdb\b|\bdb\b|ups\b|solar", re.I)),
    ("External Works", re.compile(r"site development|external work|landscap|asphalt|paving|interlock|kerb|"
                                  r"boundary wall|fence|gate|road|walkway|parking|site work", re.I)),
    ("Architectural", re.compile(r"finish|plaster|paint|tile|tiling|ceiling|door|window|glazing|curtain wall|"
                                 r"cladding|partition|waterproof|insulation|thermal|moisture|specialt|"
                                 r"joinery|ironmongery|epoxy|flooring|architect", re.I)),
    ("Civil & Structural", re.compile(r"concrete|excavat|backfill|reinforc|rebar|formwork|masonry|block ?work|"
                                      r"steel structure|structural|foundation|footing|pile|metal work|"
                                      r"pre-?engineered|civil|earthwork|screed", re.I)),
]

# CSI divisions -> discipline
_CSI = {
    "1": "Other Disciplines", "2": "External Works", "3": "Civil & Structural", "4": "Civil & Structural",
    "5": "Civil & Structural", "6": "Architectural", "7": "Architectural", "8": "Architectural",
    "9": "Architectural", "10": "Architectural", "11": "Other Disciplines", "12": "Architectural",
    "13": "Civil & Structural", "14": "Other Disciplines", "15": "Mechanical / HVAC", "16": "Electrical",
    "21": "Firefighting", "22": "Plumbing & Drainage", "23": "Mechanical / HVAC", "26": "Electrical",
    "27": "ELV", "28": "ELV", "31": "External Works", "32": "External Works", "33": "External Works",
}


def classify(*texts: Optional[str], default: Optional[str] = None) -> Optional[str]:
    """Return the discipline whose keywords appear first in the given texts (most specific text first)."""
    for t in texts:
        if not t:
            continue
        for disc, pat in _RULES:
            if pat.search(t):
                return disc
    return default


def from_division(div: Optional[str]) -> Optional[str]:
    if not div:
        return None
    m = re.search(r"(?:div(?:ision)?\.?\s*)?(\d{1,2})", str(div), re.I)
    return _CSI.get(m.group(1).lstrip("0")) if m else None


def normalise(name: Optional[str]) -> Optional[str]:
    """Map a free-text discipline (from a document or the AI) onto the canonical list."""
    if not name:
        return None
    for d in DISCIPLINES:
        if name.strip().lower() == d.lower():
            return d
    low = name.lower()
    if "general" in low or "prelim" in low or "equipment" in low or "convey" in low:
        return "Other Disciplines"
    return classify(name, default="Other Disciplines")


BUILDING_PATTERNS = [
    ("B01", re.compile(r"\bmain (factory )?building\b|\bfactory building\b|\(?b0?1\)?\b", re.I)),
    ("B02", re.compile(r"\badmin|\bb0?2\b", re.I)),
    ("B03", re.compile(r"refrig|refig|\bb0?3\b", re.I)),
    ("B04", re.compile(r"electrical (building|room|bldg)|\bb0?4\b", re.I)),
    ("B05", re.compile(r"utility|\bb0?5\b", re.I)),
    ("B06", re.compile(r"secu?ir?ty (building|bldg|buiding|entrance)|\bb0?6\b", re.I)),
    ("B07", re.compile(r"guard|\bb0?7\b", re.I)),
    ("SITE", re.compile(r"site (plan|work|plumbing)|external", re.I)),
]


def building_from_text(*texts: Optional[str]) -> Optional[str]:
    for t in texts:
        if not t:
            continue
        hits = [b for b, p in BUILDING_PATTERNS if p.search(t)]
        if len(hits) == 1:
            return hits[0]
    return None
