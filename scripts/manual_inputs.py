"""Inputs transcribed by hand from sources that cannot be parsed reliably.

Each block names the document it was transcribed from.  Keep these in sync with the
source documents; everything else is read automatically by extract_data.py.
"""

# Project brief: specified construction duration.
SPECIFIED_DURATION_DAYS = 375

# AR-A1-010.pdf (Master Site Plan) - Land Utility Schedule, Schedule of Set Back, building labels.
DRAWING_AREAS = {
    "source": "AR-A1-010.pdf - Master Site Plan, Land Utility Schedule (Rev 02, 09 Apr 26)",
    "totalLotArea": 10397.00,
    "builtUpArea": 6616.23,
    "landUse": [
        {"name": "Built-up area", "area": 6616.23, "pct": 63.63},
        {"name": "Sidewalk area", "area": 457.93, "pct": 4.40},
        {"name": "Car parking area", "area": 586.09, "pct": 5.64},
        {"name": "Loading / unloading area", "area": 408.60, "pct": 3.93},
        {"name": "Green area", "area": 137.95, "pct": 1.33},
        {"name": "Setbacks / asphalt road area", "area": 2190.60, "pct": 21.07},
    ],
    "functionalAreas": [
        {"name": "Admin area (2 floors)", "area": 986.69, "pctOfBuilt": 14.91, "height": "20.00 m"},
        {"name": "Workers facilities (first aid, toilets, pantry, archive, prayer room, drivers waiting / multipurpose hall)",
         "area": 828.69, "pctOfBuilt": 12.53, "height": None},
        {"name": "Production facility area", "area": 2752.40, "pctOfBuilt": 41.60, "height": "+11.03 m"},
        {"name": "Storage area / hangar", "area": 1246.15, "pctOfBuilt": 18.83, "height": "+18.30 m"},
    ],
    "setbacks": {"north": {"length": 144.23, "setback": 14.96}, "east": {"length": 72.35, "setback": 6.00},
                 "west": {"length": 71.85, "setback": 10.06}, "south": {"length": 144.16, "setback": 8.13}},
    "buildingsOnPlan": [
        {"no": 1, "code": "B01", "name": "Factory Building"},
        {"no": 2, "code": "B02", "name": "Administration Building"},
        {"no": 3, "code": "B03", "name": "Centralized Refrigeration Plant"},
        {"no": 4, "code": "B04", "name": "Electrical Building"},
        {"no": 5, "code": "B05", "name": "Utility Building (incl. synchronization generator room, pump room)"},
        {"no": 6, "code": "B06", "name": "Security Building"},
        {"no": 7, "code": "B07", "name": "Guard Room"},
    ],
    "offices": None,
}

# 10.4 Electrical Material Submission Plan.pdf (updated 9-Sep-2026) - one table, transcribed.
# options = (manufacturer, supplier)
ELECTRICAL_PLAN = [
    {"ref": "EL.01", "system": "Power", "material": "Cable tray / trunking system", "options": [("UNITECH", "UNITECH"), ("KSC", "KSC")], "ls": "SHORT", "lead": "4-6"},
    {"ref": "EL.02", "system": "Power", "material": "LV power cables", "options": [("BAHRA CABLES", "Electric-House KSA"), ("Riyadh CABLES", "Malajlan")], "ls": "LONG", "lead": "10-12"},
    {"ref": "EL.03", "system": "Power", "material": "Panel boards", "options": [("SCHNEIDER", "Electric-House KSA"), ("ABB", "Al Ojaimi")], "ls": "LONG", "lead": "10-14"},
    {"ref": "EL.04", "system": "Power", "material": "Disconnect switch / isolators", "options": [("ABB", "SESCO KSA"), ("Legrand", "Electric-House KSA")], "ls": "LONG", "lead": "10-12"},
    {"ref": "EL.05", "system": "Power", "material": "Wiring devices", "options": [("Legrand", "Electric-House KSA"), ("MK", "Al Nasser")], "ls": "LONG", "lead": "10-12"},
    {"ref": "EL.06", "system": "Lighting", "material": "Lighting fixture", "options": [("NLC", "NLC")], "ls": "LONG", "lead": "10-12"},
    {"ref": "EL.07", "system": "Power", "material": "Uninterruptible power supply (UPS)", "options": [("Riello", "AL-Assas"), ("APC", "Global Distribution / Electric-House KSA")], "ls": "LONG", "lead": "16-18"},
    {"ref": "EL.08", "system": "Containment", "material": "PVC conduits and accessories", "options": [("SAUDI EGA", "KSC"), ("DECODUCT", "Electric-House KSA")], "ls": "SHORT", "lead": "3-4"},
    {"ref": "EL.09", "system": "Containment", "material": "Steel EMT / GRS / liquid-tight flexible conduits and fittings", "options": [("PANASONIC", "Electric-House KSA"), ("ITCC", "AKH")], "ls": "SHORT", "lead": "3-4"},
    {"ref": "EL.10", "system": "Containment", "material": "Boxes and covers", "options": [("AL-ROUF", "Emdad Alfareed"), ("AL-FANAR", "Emdad Alfareed")], "ls": "SHORT", "lead": "3-4"},
    {"ref": "EL.11", "system": "Power", "material": "Diesel generator", "options": [("Cummins", "Cummins Arabia")], "ls": "LONG", "lead": "7-10"},
    {"ref": "EL.12", "system": "Earthing", "material": "Earthing / bonding system", "options": [("FURSE", "Khereiji Showrooms Co."), ("BAHRA", "Not stated in plan")], "ls": "SHORT", "lead": "3-4"},
    {"ref": "EL.13", "system": "Earthing", "material": "Lightning protection system", "options": [("FURSE", "Khereiji Showrooms Co."), ("BAHRA", "Not stated in plan")], "ls": "SHORT", "lead": "3-4"},
    {"ref": "EL.14", "system": "MV", "material": "Medium-voltage transformer", "options": [("AL-Fanar", "AL-Fanar")], "ls": "LONG", "lead": "12-18"},
    {"ref": "EL.15", "system": "MV", "material": "Ring main unit", "options": [("AL-Fanar", "AL-Fanar")], "ls": "LONG", "lead": "12-18"},
    {"ref": "EL.16", "system": "MV", "material": "Medium-voltage switchgear", "options": [("AL-Fanar", "AL-Fanar")], "ls": "LONG", "lead": "12-18"},
    {"ref": "EL.17", "system": "Low current", "material": "Communication cabinets, racks, frames & enclosures", "options": [("CISCO", "AL-Madar"), ("3M", "Saudi Media")], "ls": "LONG", "lead": "10-12"},
    {"ref": "EL.18", "system": "Low current", "material": "Data passive components", "options": [("LEVITON", "AL-Madar"), ("Corning", "AL-Madar")], "ls": "LONG", "lead": "6-8"},
    {"ref": "EL.19", "system": "Low current", "material": "Fiber optic cable", "options": [("LEVITON", "AL-Madar"), ("Corning", "AL-Madar")], "ls": "LONG", "lead": "6-8"},
    {"ref": "EL.20", "system": "Low current", "material": "Data active components", "options": [("CISCO", "AL-Madar"), ("Aruba", "Saudi Media")], "ls": "LONG", "lead": "12-16"},
    {"ref": "EL.21", "system": "Low current", "material": "Fire detection & alarm system", "options": [("SIMPLEX", "SETRA KSA"), ("Esser", "CSC")], "ls": "LONG", "lead": "8-10"},
    {"ref": "EL.22", "system": "Low current", "material": "Access control system", "options": [("Honeywell", "CSC"), ("Rockwell", "AL-Madar")], "ls": "LONG", "lead": "8-10"},
    {"ref": "EL.23", "system": "Low current", "material": "CCTV system", "options": [("Dahua", "Matbouli"), ("Bosch", "Crystalnetworks")], "ls": "LONG", "lead": "8-10"},
    {"ref": "EL.24", "system": "Low current", "material": "BMS system", "options": [("SIEMENS", "HCS"), ("Honeywell", "CSC")], "ls": "LONG", "lead": "8-10"},
]

# Submission-plan item -> item(s) in the preferred manufacturers list.
# Keys: ELEC-n / MECH-n / CIVI-n = section + item number in the .doc list.
BRAND_MAP = {
    "EL.01": ["ELEC-10"], "EL.02": ["ELEC-3"], "EL.03": ["ELEC-2"], "EL.04": ["ELEC-6"], "EL.05": ["ELEC-5"],
    "EL.06": ["ELEC-7"], "EL.07": ["ELEC-15"], "EL.08": ["ELEC-18"], "EL.09": ["ELEC-19"], "EL.10": ["ELEC-26"],
    "EL.11": ["ELEC-13"], "EL.12": ["ELEC-8"], "EL.13": ["ELEC-8"], "EL.14": ["ELEC-17"], "EL.15": ["ELEC-1"],
    "EL.16": ["ELEC-1"], "EL.17": ["ELEC-31"], "EL.18": ["ELEC-33"], "EL.19": ["ELEC-4", "ELEC-33"],
    "EL.20": ["ELEC-11", "ELEC-34"], "EL.21": ["ELEC-9"], "EL.22": ["ELEC-22"], "EL.23": ["ELEC-12"], "EL.24": ["ELEC-25"],
    "ME.01": ["MECH-18"], "ME.02": ["MECH-18"], "ME.03": ["MECH-9"], "ME.04": ["MECH-81"], "ME.05": ["MECH-21"],
    "ME.06": ["MECH-21"], "ME.07": ["MECH-52"], "ME.08": ["MECH-37"], "ME.09": ["MECH-19"], "ME.10": ["MECH-20"],
    "ME.11": ["MECH-42"], "ME.12": ["MECH-16"], "ME.13": ["MECH-16"], "ME.14": ["MECH-16"], "ME.15": ["MECH-45"],
    "ME.16": ["MECH-16"], "ME.17": ["MECH-14"], "ME.18": ["MECH-32"], "ME.19": ["MECH-20"], "ME.20": ["MECH-22"],
    "ME.21": ["MECH-1"], "ME.22": ["MECH-43"], "ME.23": ["MECH-17", "MECH-85"], "ME.24": ["MECH-39"],
    "ME.25": ["MECH-36"], "ME.26": ["MECH-44"], "ME.27": ["MECH-2"], "ME.28": ["MECH-10"], "ME.29": ["MECH-12"],
    "ME.30": ["MECH-11"], "ME.31": ["MECH-3", "MECH-88"], "ME.32": ["MECH-6"], "ME.33": ["MECH-5"], "ME.34": ["MECH-4"],
    "ME.35": ["MECH-50", "MECH-8"], "ME.36": ["MECH-4"], "ME.37": ["MECH-29"], "ME.38": ["MECH-30"],
    "ME.39": ["MECH-43"], "ME.40": ["MECH-75"], "ME.41": [], "ME.42": [], "ME.43": [], "ME.44": ["MECH-89"],
}

# Spelling variants seen in the documents (normalised lower-case, no punctuation).
BRAND_ALIASES = {
    "nlc": "nationallighting",       # NLC = National Lighting Co.
    "itcc": "ittc",                  # spelled ITCC in plan, ITTC in list
    "kimmco": "kimco",
    "atlasco": "atlascopco",
    "pegler": "peglar",
}

# Brands proposed in the plans that are of Chinese origin (spec note: Chinese origin not accepted).
CHINESE_ORIGIN_BRANDS = {"dahua"}

# Value engineering opportunities.  Each entry cites the source text.  "match" selects BOQ
# items whose current value is at stake (computed by extract_data.py).  No savings figure is
# given unless the sources contain one.
VALUE_ENGINEERING = [
    {
        "id": "VE-01", "discipline": "Equipment & Conveying", "title": "Elevators - Hyundai in lieu of Kone",
        "original": "Preferred manufacturers list: Elevators / dumb waiter - Kone. BOQ Div 14 allows Hyundai, Kone, OTIS or approved equivalent.",
        "proposed": "Hyundai elevators: passenger 450 kg, service 1,350 kg (Price tags & assumptions, item 9).",
        "implications": "Deviation from the preferred list; needs consultant approval as approved-equal. Capacities follow architectural drawings.",
        "recommendation": "Obtain a Kone quotation so the price difference can be shown, then submit Hyundai as approved-equal with the comparison.",
        "source": "x.Bill - Price tags & assumptions #9; Div 14; preferred manufacturers list",
        "match": {"bills": ["DIV14"], "pattern": "lift|elevator|passenger|administration area"},
    },
    {
        "id": "VE-02", "discipline": "Civil & Structural", "title": "Main Building excavation - open cut in lieu of shoring",
        "original": "Shoring where excavation exceeds the geotechnical 1.5 m trigger.",
        "proposed": "No shoring for the Main Building: open cut at 2H:1V slope for the 1.5 m deep excavation, provided setback allows (assumption 11).",
        "implications": "Depth is at, not beyond, the 1.5 m trigger. Requires enough setback around the excavation perimeter.",
        "recommendation": "Confirm with the geotechnical engineer and check available setback on the site plan before relying on the saving.",
        "source": "x.Bill - Price tags & assumptions #11",
        "match": {"bills": ["DIV02", "DIV03"], "pattern": "shoring"},
    },
    {
        "id": "VE-03", "discipline": "Civil & Structural", "title": "Admin Building shoring - soldier pile & lagging",
        "original": "Shoring system not defined for the ~4-5 m Admin Building excavation.",
        "proposed": "Soldier pile & lagging or sheet-pile wall: ~35 piles at 2.5 m c/c, 12-13 m long (~420-450 lm bored piling, 600-800 mm dia), lagging ~435 m2 (assumptions 12-13).",
        "implications": "Cohesionless sand, groundwater below excavation so no dewatering. Quantities are estimator assumptions, not measured.",
        "recommendation": "Have the shoring designed and priced by a specialist; compare with sheet piling before award.",
        "source": "x.Bill - Price tags & assumptions #12-13",
        "match": {"bills": ["DIV02", "DIV03"], "pattern": "shoring|soldier|sheet pile|lagging"},
    },
    {
        "id": "VE-04", "discipline": "Mechanical", "title": "Nitrogen generator fed from central compressed air",
        "original": "Nitrogen generator package per BOQ.",
        "proposed": "Package with desiccant air dryer fed from the centralised compressed-air system; no separate air compressor (assumption 10).",
        "implications": "Central compressed-air plant must be sized for the nitrogen generator demand.",
        "recommendation": "Confirm compressed-air capacity with the process engineer and get written acceptance from the client.",
        "source": "x.Bill - Price tags & assumptions #10",
        "match": {"bills": ["M-B01", "M-B02", "M-B03", "M-B04", "M-B05", "M-B06", "M-B07", "M-SITE"], "pattern": "nitrogen"},
    },
    {
        "id": "VE-05", "discipline": "Architectural", "title": "Floor tiles from local manufacturer",
        "original": "Preferred list: ceramic/porcelain tiles - RAK, Saudi Ceramics; terrazzo/cement tiles - Artic.",
        "proposed": "Flooring items 9.2.19, 9.2.22 and 9.2.23 priced on a local manufacturer (assumption 4).",
        "implications": "Brand approval needed; check slip resistance and chemical resistance for production areas.",
        "recommendation": "Submit samples early with the local manufacturer's test certificates.",
        "source": "x.Bill - Price tags & assumptions #4",
        "match": {"bills": ["DIV09"], "codes": ["9.2.19", "9.2.22", "9.2.23"]},
    },
    {
        "id": "VE-06", "discipline": "Electrical", "title": "ATS - non-UL listed unit",
        "original": "ATS as per specification.",
        "proposed": "Non-UL listed ATS (assumption 7).",
        "implications": "If the specification requires UL listing, this is a technical deviation.",
        "recommendation": "Check the specification clause; if UL is required, price the UL option and present both.",
        "source": "x.Bill - Price tags & assumptions #7",
        "match": {"bills": ["E-B01", "E-B02", "E-B03", "E-B04", "E-B05", "E-B06", "E-B07", "E-SITE"], "pattern": r"\bATS\b|automatic transfer"},
    },
    {
        "id": "VE-07", "discipline": "Mechanical", "title": "Stainless steel pipe origin",
        "original": "Preferred list: stainless steel 304L & 316L seamless Sch40 - made in Italy.",
        "proposed": "Sterk Staal (Netherlands), Venus / Scoda (India) via Orbit Trading (mechanical submission plan item 15).",
        "implications": "Deviation from the specified origin; mill certificates and orbital welding compatibility to be proven.",
        "recommendation": "Submit as alternative with mill test certificates; quote the Italian option to quantify the saving.",
        "source": "Mechanical Material Submission Plan #15; preferred manufacturers list #45",
        "match": {"bills": ["M-B01", "M-B02", "M-B03", "M-B04", "M-B05", "M-B06", "M-B07", "M-SITE"], "pattern": r"s\.?s\.?\s?3(04|16)|stainless"},
    },
    {
        "id": "VE-08", "discipline": "Mechanical", "title": "VRF / FCU / FAHU brand range",
        "original": "Preferred list: AC units - Daikin (Japan), Trane (USA), York (USA).",
        "proposed": "Carrier / Daikin / LG / Trane (mechanical submission plan items 1-2).",
        "implications": "Carrier and LG are outside the preferred list and need approval.",
        "recommendation": "Use competitive tendering across the four brands; submit the selected non-listed brand as approved-equal.",
        "source": "Mechanical Material Submission Plan #1-2",
        "match": {"bills": ["M-B01", "M-B02", "M-B03", "M-B04", "M-B05", "M-B06", "M-B07", "M-SITE"], "pattern": r"\bvrf\b|fan coil|\bfcu\b|fahu|fresh air handling"},
    },
    {
        "id": "VE-09", "discipline": "Electrical", "title": "MV switchgear / RMU - Alfanar in lieu of ABB",
        "original": "Preferred list: MV switchgear - ABB.",
        "proposed": "AL-Fanar for MV switchgear and ring main unit (electrical submission plan items 15-16).",
        "implications": "Local manufacture may shorten the 12-18 week lead time; deviation needs SEC/consultant approval.",
        "recommendation": "Confirm SEC approval of the Alfanar models and request ABB pricing to quantify the difference.",
        "source": "10.4 Electrical Material Submission Plan #15-16",
        "match": {"bills": ["E-B01", "E-B02", "E-B03", "E-B04", "E-B05", "E-B06", "E-B07", "E-SITE"], "pattern": r"ring main|\brmu\b|medium.voltage|\bmv\b switch"},
    },
]
