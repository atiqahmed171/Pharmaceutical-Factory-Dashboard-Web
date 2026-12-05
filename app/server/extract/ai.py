"""Claude API integration: document recognition, extraction (incl. scanned PDFs and images) and insights.

All calls use structured outputs so the response is schema-valid JSON.  Nothing here writes to the
database: callers store the results as *pending review* data.
"""
from __future__ import annotations

import base64
import json
import logging
from typing import Any, Optional

from ..config import ANTHROPIC_MODEL, ai_available
from ..db import DOC_TYPES
from ..disciplines import DISCIPLINES

log = logging.getLogger("ai")

NUM = {"type": ["number", "null"]}
STR = {"type": ["string", "null"]}

ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "source_ref": {"type": "string", "description": "Page number / sheet and row / table reference"},
        "plot": STR, "building": STR, "floor": STR,
        "discipline": STR, "division": STR, "section": STR,
        "item_code": STR, "description": {"type": "string"}, "unit": STR,
        "qty": NUM, "unit_rate": NUM, "amount": NUM,
        "material": NUM, "labour": NUM, "equipment": NUM, "subcontract": NUM, "direct_cost": NUM,
        "manhours": NUM, "supplier": STR, "brand": STR,
    },
    "required": ["source_ref", "plot", "building", "floor", "discipline", "division", "section", "item_code",
                 "description", "unit", "qty", "unit_rate", "amount", "material", "labour", "equipment",
                 "subcontract", "direct_cost", "manhours", "supplier", "brand"],
    "additionalProperties": False,
}

COST_LINE_SCHEMA = {
    "type": "object",
    "properties": {
        "label": {"type": "string"}, "building": STR, "plot": STR, "discipline": STR, "division": STR,
        "material": NUM, "labour": NUM, "equipment": NUM, "subcontract": NUM, "direct_cost": NUM,
        "overhead": NUM, "profit": NUM, "selling": NUM, "manhours": NUM, "source_ref": {"type": "string"},
    },
    "required": ["label", "building", "plot", "discipline", "division", "material", "labour", "equipment",
                 "subcontract", "direct_cost", "overhead", "profit", "selling", "manhours", "source_ref"],
    "additionalProperties": False,
}

EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "doc_type": {"type": "string", "enum": list(DOC_TYPES.keys())},
        "doc_type_confidence": {"type": "number"},
        "summary": {"type": "string"},
        "project_name": STR, "plot_number": STR, "building": STR, "discipline": STR,
        "supplier": STR, "document_date": STR, "revision": STR, "currency": STR,
        "duration_days": NUM, "duration_text": STR, "start_date": STR, "finish_date": STR,
        "overhead_pct": NUM, "profit_pct": NUM,
        "milestones": {"type": "array", "items": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "planned_date": STR, "actual_date": STR,
                           "critical": {"type": "boolean"}, "discipline": STR, "source_ref": {"type": "string"}},
            "required": ["name", "planned_date", "actual_date", "critical", "discipline", "source_ref"],
            "additionalProperties": False}},
        "items": {"type": "array", "items": ITEM_SCHEMA},
        "cost_lines": {"type": "array", "items": COST_LINE_SCHEMA},
        "stated_totals": {"type": "array", "items": {
            "type": "object",
            "properties": {"label": {"type": "string"}, "amount": {"type": "number"}, "ref": {"type": "string"}},
            "required": ["label", "amount", "ref"], "additionalProperties": False}},
        "key_points": {"type": "array", "items": {"type": "string"},
                       "description": "Inclusions, exclusions, qualifications, client comments, conditions"},
        "missing_information": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["doc_type", "doc_type_confidence", "summary", "project_name", "plot_number", "building",
                 "discipline", "supplier", "document_date", "revision", "currency", "duration_days",
                 "duration_text", "start_date", "finish_date", "overhead_pct", "profit_pct", "milestones",
                 "items", "cost_lines", "stated_totals", "key_points", "missing_information"],
    "additionalProperties": False,
}

SYSTEM = f"""You extract data from construction project documents (BOQs, quotations, cost estimates, programmes,
specifications, contracts, client comments) for a project cost management system.

Rules:
- Copy numbers exactly as written in the document. Never estimate, round, infer or fill in a value that is not
  in the document: use null when a value is absent or illegible. Reviewers rely on this.
- One entry in "items" per priced or quantified line (BOQ item, quotation line, schedule line, man-hour line).
  Give the full description, including the parent heading text when the line text alone is ambiguous.
- source_ref: the page number (e.g. "p.3") or sheet/row where the value appears.
- discipline must be one of: {", ".join(DISCIPLINES)}; or null if it cannot be told.
- building: the building number/code exactly as the document names it (e.g. "B01"), or null.
- Dates as YYYY-MM-DD when the document gives a full date; otherwise copy the text.
- duration_days only if the document states a duration; if stated in months or weeks put the original text in
  duration_text and leave duration_days null.
- doc_type values: {json.dumps(DOC_TYPES)}
- List clearly missing information (e.g. rates not priced, quantities blank, no dates) in missing_information.
- key_points: inclusions, exclusions, assumptions, qualifications, conditions, client comments (short sentences).
"""


def _client():
    import anthropic
    return anthropic.Anthropic(max_retries=3, timeout=600)


def _call(content: list[dict], schema: dict, *, system: str = SYSTEM, effort: str = "medium",
          max_tokens: int = 64000) -> dict:
    """One structured-output call, streamed (large outputs), with server-side refusal fallback."""
    client = _client()
    with client.beta.messages.stream(
        model=ANTHROPIC_MODEL,
        max_tokens=max_tokens,
        system=system,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": content}],
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise RuntimeError("The AI model declined to process this document.")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("The AI response was cut off (document too large for one pass).")
    text = next((b.text for b in msg.content if getattr(b, "type", "") == "text"), None)
    if not text:
        raise RuntimeError("Empty AI response")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:  # pragma: no cover - structured outputs make this unlikely
        raise RuntimeError(f"AI returned invalid JSON: {e}") from e


def extract_from_pdf_bytes(pdf: bytes, filename: str, hint: str = "", page_offset: int = 0) -> dict:
    content = [
        {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                        "data": base64.standard_b64encode(pdf).decode()},
         "title": filename},
        {"type": "text", "text": f"File name: {filename}. Pages in this part start at page {page_offset + 1}. "
                                 f"{hint}\nExtract all data per the schema."},
    ]
    return _call(content, EXTRACTION_SCHEMA)


def extract_from_image(data: bytes, media_type: str, filename: str, hint: str = "") -> dict:
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                     "data": base64.standard_b64encode(data).decode()}},
        {"type": "text", "text": f"File name: {filename}. This is a scanned/photographed page; read it carefully "
                                 f"(OCR). {hint}\nExtract all data per the schema."},
    ]
    return _call(content, EXTRACTION_SCHEMA)


def extract_from_text(text: str, filename: str, hint: str = "") -> dict:
    content = [{"type": "text", "text": f"File name: {filename}. {hint}\n\n<document>\n{text}\n</document>\n\n"
                                        "Extract all data per the schema."}]
    return _call(content, EXTRACTION_SCHEMA)


CLASSIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "doc_type": {"type": "string", "enum": list(DOC_TYPES.keys())},
        "doc_type_confidence": {"type": "number"},
        "summary": {"type": "string"},
        "project_name": STR, "plot_number": STR, "building": STR, "discipline": STR, "supplier": STR,
        "document_date": STR, "revision": STR, "duration_days": NUM, "duration_text": STR,
        "start_date": STR, "finish_date": STR,
        "key_points": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["doc_type", "doc_type_confidence", "summary", "project_name", "plot_number", "building",
                 "discipline", "supplier", "document_date", "revision", "duration_days", "duration_text",
                 "start_date", "finish_date", "key_points"],
    "additionalProperties": False,
}


def classify_preview(preview: str, filename: str) -> dict:
    """Identify the document type and header data from a preview (sheet names + first rows)."""
    content = [{"type": "text", "text": f"File name: {filename}\n\n<preview>\n{preview}\n</preview>\n\n"
                                        "Identify the document type and header information. The line items "
                                        "are parsed separately; do not list them."}]
    return _call(content, CLASSIFY_SCHEMA, effort="low", max_tokens=16000)


INSIGHT_SCHEMA = {
    "type": "object",
    "properties": {
        "insights": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": [
                    "cost_optimisation", "missing_item", "rate_anomaly", "scope_gap", "duplicate",
                    "quotation_comparison", "budget_overrun", "discipline_risk", "qualification",
                    "commercial_risk", "programme_risk"]},
                "severity": {"type": "string", "enum": ["high", "medium", "low", "info"]},
                "title": {"type": "string"},
                "detail": {"type": "string"},
                "recommendation": {"type": "string"},
                "discipline": STR,
                "cost_impact": NUM,
                "item_ids": {"type": "array", "items": {"type": "integer"}},
                "document_ids": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["category", "severity", "title", "detail", "recommendation", "discipline",
                         "cost_impact", "item_ids", "document_ids"],
            "additionalProperties": False}},
    },
    "required": ["insights"],
    "additionalProperties": False,
}

INSIGHT_SYSTEM = """You are a senior quantity surveyor / cost manager reviewing a construction project's extracted
cost data. Give specific, evidence-based findings: cost optimisation opportunities, missing BOQ items, unusual unit
rates, scope gaps and exclusions, duplicates, quotation comparisons, budget overruns, discipline cost risks,
qualifications/assumptions and commercial risks.

Rules:
- Every finding must cite the evidence: put the ids of the items (item_ids) and documents (document_ids) you rely
  on, taken only from the data given. Findings with no supporting ids will be discarded.
- Quote figures from the data; do not invent quantities, rates or prices. cost_impact only when it can be
  computed from the data given (state the arithmetic in detail), else null.
- These are recommendations for human review. Do not claim any value has been changed.
- 8 to 25 findings, most important first."""


def generate_insights(context: dict) -> list[dict]:
    content = [{"type": "text", "text": "<project_data>\n" + json.dumps(context, default=str) +
                "\n</project_data>\n\nReview the data and return findings per the schema."}]
    out = _call(content, INSIGHT_SCHEMA, system=INSIGHT_SYSTEM, effort="high")
    return out.get("insights", [])


def available() -> bool:
    return ai_available()


def safe(fn, *a, **k) -> tuple[Optional[Any], Optional[str]]:
    """Run an AI call, returning (result, error_message)."""
    try:
        return fn(*a, **k), None
    except Exception as e:  # noqa: BLE001 - surface any API error to the reviewer
        log.exception("AI call failed")
        return None, f"{type(e).__name__}: {e}"
