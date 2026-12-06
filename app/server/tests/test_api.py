"""End-to-end API tests: auth/roles, upload -> extract -> review -> approve -> dashboard, revisions, locking,
exports and audit.  Run from app/:  python -m pytest server/tests -q
"""
from __future__ import annotations

import io
import os
import tempfile
import time

import openpyxl  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from server.auth import hash_password  # noqa: E402
from server.db import Project, SessionLocal, User, init_db  # noqa: E402
from server.main import app  # noqa: E402

H = {"X-Requested-With": "pcm"}
PID = 0


def boq_xlsx(rows: list[tuple]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "B01 Mechanical"
    ws.append(["Project X - Bill of Quantities"])
    ws.append([])
    ws.append(["Item", "Description", "Unit", "Qty", "Rate", "Amount", "Material", "Labour", "Direct Cost", "Manhours"])
    ws.append(["15.1", "PLUMBING"])
    ws.append(["15.1.1", "Supply and install UPVC drainage pipes"])
    for r in rows:
        ws.append(list(r))
    ws.append([None, "TOTAL", None, None, None, sum(r[5] for r in rows)])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    init_db()
    db = SessionLocal()
    for role in ("admin", "estimator", "reviewer", "viewer"):
        db.add(User(email=f"{role}@t.test", name=role, role=role, password_hash=hash_password("password-123")))
    p = Project(code="P1", name="Test project", contractual_days=375, contractual_days_source="brief",
                overhead_pct=19, buildings={"B01": "Main"})
    db.add(p)
    db.commit()
    global PID
    PID = p.id
    db.close()
    with TestClient(app) as c:
        yield c


def login(c: TestClient, role: str) -> None:
    c.cookies.clear()
    r = c.post("/api/auth/login", json={"email": f"{role}@t.test", "password": "password-123"})
    assert r.status_code == 200, r.text


def wait_doc(c: TestClient, doc_id: int) -> dict:
    for _ in range(100):
        d = c.get(f"/api/documents/{doc_id}").json()
        if d["status"] not in ("uploaded", "processing"):
            return d
        time.sleep(0.1)
    raise AssertionError("processing timed out")


def test_auth_and_roles(client):
    assert client.get("/api/projects").status_code == 401
    r = client.post("/api/auth/login", json={"email": "viewer@t.test", "password": "wrong"})
    assert r.status_code == 401
    login(client, "viewer")
    assert client.get("/api/projects").status_code == 200
    r = client.post(f"/api/projects/{PID}/documents", files={"files": ("a.xlsx", b"x")}, headers=H)
    assert r.status_code == 403
    # CSRF header required for cookie-authenticated writes
    login(client, "estimator")
    r = client.post(f"/api/projects/{PID}/documents", files={"files": ("a.xlsx", b"x")})
    assert r.status_code == 403


def test_full_workflow(client):
    login(client, "estimator")
    rows = [("A", "Ø110 UPVC pipe", "LM", 100, 50, 5000, 2000, 1000, 3000, 40),
            ("B", "Ø75 UPVC pipe", "LM", 10, 30, 300, 100, 50, 150, 4),
            ("C", "Ø50 UPVC pipe", "LM", 20, 20, 999, 100, 50, 150, 3)]          # 20 x 20 != 999
    r = client.post(f"/api/projects/{PID}/documents", files={"files": ("B01 Plumbing BOQ R1.xlsx", boq_xlsx(rows))},
                    data={"doc_type": "boq"}, headers=H)
    assert r.status_code == 200, r.text
    doc_id = r.json()[0]["id"]
    d = wait_doc(client, doc_id)
    assert d["status"] == "pending_review", d.get("error")
    assert d["item_count"] == 3
    items = client.get(f"/api/documents/{doc_id}/items").json()["rows"]
    c = next(i for i in items if i["item_code"] == "C")
    assert any(x["code"] == "math_mismatch" for x in c["issues"])
    assert c["building"] == "B01" and c["discipline"] == "Plumbing & Drainage"
    # estimator corrects the value
    r = client.patch(f"/api/items/{c['id']}", json={"changes": {"amount": 400}}, headers=H)
    assert r.status_code == 200 and not any(x["code"] == "math_mismatch" for x in r.json()["issues"])
    # estimator cannot approve
    assert client.post(f"/api/documents/{doc_id}/approve", json={}, headers=H).status_code == 403
    # dashboard does not include unapproved data
    assert client.get(f"/api/projects/{PID}/dashboard").json()["kpis"]["selling"] is None

    login(client, "reviewer")
    r = client.post(f"/api/documents/{doc_id}/approve", json={"comment": "ok"}, headers=H)
    assert r.status_code == 200 and r.json()["status"] == "approved"
    k = client.get(f"/api/projects/{PID}/dashboard").json()["kpis"]
    assert k["selling"] == pytest.approx(5700)
    assert k["direct_cost"] == pytest.approx(3300)
    assert k["overhead"] == pytest.approx(3300 * 0.19)
    assert k["manhours"] == pytest.approx(47)
    assert k["profit_margin_pct"] == pytest.approx((5700 - 3300 - 627) / 5700 * 100)
    dd = client.get(f"/api/projects/{PID}/dashboard", params={"discipline": "Electrical"}).json()
    assert dd["kpis"]["selling"] is None

    # approved records are locked for non-admins
    login(client, "estimator")
    r = client.patch(f"/api/items/{c['id']}", json={"changes": {"qty": 1}}, headers=H)
    assert r.status_code == 403
    login(client, "admin")
    r = client.patch(f"/api/items/{c['id']}", json={"changes": {"qty": 20}}, headers=H)
    assert r.status_code == 400          # reason required
    r = client.patch(f"/api/items/{c['id']}", json={"changes": {"qty": 20}, "reason": "Typo in source"}, headers=H)
    assert r.status_code == 200
    assert client.delete(f"/api/documents/{doc_id}", headers=H).status_code == 409

    # revision: qty change on A, rate change on B, C deleted, D added
    login(client, "estimator")
    rows2 = [("A", "Ø110 UPVC pipe", "LM", 120, 50, 6000, 2400, 1200, 3600, 48),
             ("B", "Ø75 UPVC pipe", "LM", 10, 35, 350, 100, 50, 150, 4),
             ("D", "Ø160 UPVC pipe", "LM", 5, 80, 400, 200, 50, 250, 2)]
    r = client.post(f"/api/projects/{PID}/documents", files={"files": ("B01 Plumbing BOQ R2.xlsx", boq_xlsx(rows2))},
                    data={"doc_type": "revised_boq"}, headers=H)
    rev = wait_doc(client, r.json()[0]["id"])
    assert rev["revision_no"] == 1 and rev["previous_id"] == doc_id
    s = rev["comparison"]["summary"]
    assert (s["added"], s["deleted"], s["modified"]) == (1, 1, 2)
    assert s["qty_changes"] == 1 and s["rate_changes"] == 1
    assert s["variation"] == pytest.approx(6750 - 5700)
    login(client, "reviewer")
    client.post(f"/api/documents/{rev['id']}/approve", json={}, headers=H)
    assert client.get(f"/api/documents/{doc_id}").json()["status"] == "superseded"
    assert client.get(f"/api/projects/{PID}/dashboard").json()["kpis"]["selling"] == pytest.approx(6750)

    # insights, exports, audit
    assert client.post(f"/api/projects/{PID}/insights/run", headers=H).status_code == 200
    x = client.get(f"/api/projects/{PID}/export.xlsx")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    p = client.get(f"/api/projects/{PID}/export.pdf", params={"building": "B01"})
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    log = client.get("/api/audit", params={"project_id": PID}).json()["rows"]
    actions = {a["action"] for a in log}
    assert {"document.uploaded", "document.approved", "item.edited", "item.override", "export.pdf"} <= actions


def test_unsupported_and_admin(client):
    login(client, "admin")
    r = client.post(f"/api/projects/{PID}/documents", files={"files": ("virus.exe", b"MZ")}, headers=H)
    assert r.status_code == 400
    r = client.post("/api/users", json={"email": "new.user@example.com", "name": "N", "role": "viewer",
                                        "password": "long-password-1"}, headers=H)
    assert r.status_code == 200
    assert client.get("/api/admin/backup").status_code == 200


def test_files_survive_lost_disk(client, monkeypatch):
    """Hosts without a persistent disk (Render free): files kept in the database come back after a restart."""
    from pathlib import Path

    from server import storage
    from server.db import Document
    monkeypatch.setattr(storage, "STORE_FILES_IN_DB", True)
    login(client, "estimator")
    data = boq_xlsx([("15.1.1.9", "Pipe 300mm", "m", 3, 10, 30, 20, 10, 30, 1)])
    r = client.post(f"/api/projects/{PID}/documents", files=[("files", ("B09 - Store R0.xlsx", data))], headers=H)
    assert r.status_code == 200, r.text
    doc_id = r.json()[0]["id"]
    db = SessionLocal()
    path = Path(db.get(Document, doc_id).stored_path)
    db.close()
    path.unlink()                                   # the disk is wiped by a restart
    r = client.get(f"/api/documents/{doc_id}/file")
    assert r.status_code == 200 and r.content == data
    assert path.exists() or (storage.UPLOAD_DIR / "/".join(path.parts[-2:])).exists()
