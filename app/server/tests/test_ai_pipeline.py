"""AI extraction path (scanned PDF / image / Word) with the Claude call replaced by a canned structured response,
so the pipeline, normalisation, validation and the programme update on approval are tested without an API key."""
from __future__ import annotations

import io
import os
import uuid


import pytest  # noqa: E402

from server.db import Document, Project, SessionLocal, User, init_db  # noqa: E402
from server.extract import ai, pipeline  # noqa: E402

CANNED = {
    "doc_type": "programme", "doc_type_confidence": 0.93, "summary": "Baseline programme", "project_name": "AQUAT",
    "plot_number": "P-7", "building": "Admin Building", "discipline": None, "supplier": None,
    "document_date": "2026-11-01", "revision": "A", "currency": "SAR", "duration_days": 390, "duration_text": "390 calendar days",
    "start_date": "2027-01-10", "finish_date": "2028-02-03", "overhead_pct": None, "profit_pct": None,
    "milestones": [{"name": "Structure complete", "planned_date": "2027-06-30", "actual_date": None, "critical": True,
                    "discipline": "Civil & Structural", "source_ref": "p.2"}],
    "items": [{"source_ref": "p.3", "plot": None, "building": "B02", "floor": None, "discipline": "Electrical",
               "division": "Div 16", "section": "Manpower", "item_code": "MH-1", "description": "Electricians",
               "unit": "mh", "qty": 1200, "unit_rate": 25, "amount": 30000, "material": None, "labour": 30000,
               "equipment": None, "subcontract": None, "direct_cost": 30000, "manhours": 1200, "supplier": None,
               "brand": None},
              {"source_ref": "p.3", "plot": None, "building": None, "floor": None, "discipline": "HVAC works",
               "division": None, "section": None, "item_code": "MH-2", "description": "Duct installers",
               "unit": "mh", "qty": 10, "unit_rate": 25, "amount": 999, "material": None, "labour": None,
               "equipment": None, "subcontract": None, "direct_cost": None, "manhours": 10, "supplier": None,
               "brand": None}],
    "cost_lines": [], "stated_totals": [{"label": "Total", "amount": 30250, "ref": "p.3"}],
    "key_points": ["Programme excludes client-supplied equipment"], "missing_information": ["No actual dates"],
}


def _pdf() -> bytes:
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawImage  # an image-only page looks like a scan: draw nothing but a rectangle
    c.rect(50, 50, 200, 200, fill=1)
    c.save()
    return buf.getvalue()


@pytest.fixture()
def setup(monkeypatch):
    init_db()
    monkeypatch.setattr(ai, "available", lambda: True)
    calls = []

    def fake_call(content, schema, **kw):
        calls.append(content)
        return CANNED
    monkeypatch.setattr(ai, "_call", fake_call)
    db = SessionLocal()
    p = Project(code=f"AI-{uuid.uuid4().hex[:8]}", name="AI test", buildings={"B02": "Admin Building"})
    db.add(p)
    db.commit()
    yield db, p, calls
    db.close()


def test_scanned_pdf_goes_to_ai(setup, tmp_path):
    db, p, calls = setup
    f = tmp_path / "Programme Rev A.pdf"
    f.write_bytes(_pdf())
    d = Document(project_id=p.id, series_key="programme", title="Programme", filename=f.name, stored_path=str(f),
                 sha256="x", size=f.stat().st_size)
    db.add(d)
    db.commit()
    pipeline.process_document(d.id)
    db.expire_all()
    d = db.get(Document, d.id)
    assert d.status == "pending_review", d.error
    assert calls and calls[0][0]["type"] == "document"          # the PDF itself was sent (OCR path)
    assert d.doc_type == "programme" and d.doc_type_source == "ai"
    assert "scanned" in d.extraction_method
    its = sorted(d.items, key=lambda i: i.item_code)
    assert its[0].building == "B02" and its[0].discipline == "Electrical"
    assert its[1].discipline == "Mechanical / HVAC"               # free text mapped to the canonical list
    assert its[1].building == "B02"                               # document-level building applied
    assert any(x["code"] == "math_mismatch" for x in its[1].issues)
    assert d.extracted["duration_days"] == 390 and d.extracted["milestones"][0]["critical"]
    assert any(x["code"] == "missing_info" for x in d.issues)


def test_image_ocr(setup, tmp_path):
    db, p, calls = setup
    from PIL import Image
    f = tmp_path / "quote.png"
    Image.new("RGB", (40, 40), "white").save(f)
    d = Document(project_id=p.id, series_key="quote", title="Quote", filename=f.name, stored_path=str(f), sha256="y",
                 size=f.stat().st_size)
    db.add(d)
    db.commit()
    pipeline.process_document(d.id)
    db.expire_all()
    d = db.get(Document, d.id)
    assert d.status == "pending_review"
    assert calls[-1][0]["type"] == "image"
    assert len(d.items) == 2
