"""Initial setup: admin account, the AQUAT Makkah project and (optionally) its source documents.

  python -m server.seed                       # admin + project only
  python -m server.seed --documents           # also upload + extract the documents in ../source-data
  python -m server.seed --documents --approve # and approve the cost workbook + measured quantity sheets
  python -m server.seed --demo-users          # also create estimator / reviewer / viewer accounts

Admin credentials come from ADMIN_EMAIL / ADMIN_PASSWORD; if no password is given a random one is generated
and written to DATA_DIR/initial-credentials.txt (delete that file after the first sign-in).
"""
from __future__ import annotations

import argparse
import os
import secrets
from pathlib import Path

from sqlalchemy import select

from . import storage
from .auth import hash_password
from .config import DATA_DIR, REPO_ROOT, UPLOAD_DIR
from .db import Document, Project, SessionLocal, User, audit, init_db, now

PROJECT = {
    "code": "AQUAT-2132",
    "name": "AQUAT Makkah Factory 2132 (Pharmaceutical Factory Project)",
    "client": "AQUAT Food Industrial Company",
    "location": "MODON Industrial City, Makkah, KSA",
    "currency": "SAR",
    "contractual_days": 375,
    "contractual_days_source": "Project brief (375 days) - to be verified against the contract",
    "contractual_days_verified": False,
    "buildings": {
        "B01": "Main (Factory) Building", "B02": "Admin Building", "B03": "Refrigeration Building",
        "B04": "Electrical Building", "B05": "Utility Building", "B06": "Security Building",
        "B07": "Guard Room", "SITE": "Site Works / External", "MULTI": "Multiple buildings (combined item)",
    },
}

SEED_FILES = [
    # file, doc_type (None = auto-detect), approve on --approve
    ("x.Bill AQUAT makkah - Copy.xlsx", None, True),
    ("B01 - Main Building R4.xlsx", None, True),
    ("B02 - Admin Building R4.xlsx", None, True),
    ("B03- Refrigeration bldg R4.xlsx", None, True),
    ("B04- Electrical Building R4.xlsx", None, True),
    ("B05 - Utility Building R4.xlsx", None, True),
    ("B06- Security Buiding R4.xlsx", None, True),
    ("B07- Guard Room  R4.xlsx", None, True),
    ("Site - Plumbing  R4.xlsx", None, True),
    ("Mechanical Material Submission Plan - AQUAT MECH.xlsx", "submittal_plan", False),
    ("10.4 Electrical Material Submission Plan.pdf", "submittal_plan", False),
    ("AQUAT Makkah_LIST OF PREFERRED MANUFACTURERS SUPPLIERS-2132.doc", "tender_spec", False),
    ("AR-A1-010.pdf", "drawing", False),
]


def ensure_user(db, email: str, name: str, role: str, password: str | None) -> tuple[User, str | None]:
    u = db.scalar(select(User).where(User.email == email.lower()))
    if u:
        return u, None
    pw = password or secrets.token_urlsafe(12)
    u = User(email=email.lower(), name=name, role=role, password_hash=hash_password(pw),
             must_change_password=password is None)
    db.add(u)
    db.flush()
    audit(db, None, "user.created", entity="user", entity_id=u.id, detail={"email": u.email, "role": role, "seed": True})
    return u, (pw if password is None else None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--documents", action="store_true")
    ap.add_argument("--approve", action="store_true")
    ap.add_argument("--demo-users", action="store_true")
    ap.add_argument("--src", default=str(REPO_ROOT / "source-data"))
    args = ap.parse_args()

    init_db()
    db = SessionLocal()
    creds: list[str] = []
    admin, pw = ensure_user(db, os.environ.get("ADMIN_EMAIL", "admin@example.com"), "Administrator", "admin",
                            os.environ.get("ADMIN_PASSWORD"))
    if pw:
        creds.append(f"admin  {admin.email}  {pw}")
    if args.demo_users:
        for role in ("estimator", "reviewer", "viewer"):
            u, p = ensure_user(db, f"{role}@example.com", role.title(), role, None)
            if p:
                creds.append(f"{role:10s} {u.email}  {p}")
    project = db.scalar(select(Project).where(Project.code == PROJECT["code"]))
    if not project:
        project = Project(**PROJECT)
        db.add(project)
        db.flush()
        audit(db, admin, "project.created", project_id=project.id, entity="project", entity_id=project.id,
              detail={"seed": True})
        logo = Path(args.src) / "LOGO.jpg"
        if logo.exists():
            dest = UPLOAD_DIR / str(project.id) / "logo.jpg"
            storage.save(dest, logo.read_bytes())
            project.logo_path = str(dest)
    db.commit()

    if args.documents:
        from .extract.pipeline import process_document
        from .main import approve, ReviewIn, store_upload  # noqa: E402 - reuse the API logic

        imported = 0
        for fname, dtype, ok in SEED_FILES:
            path = Path(args.src) / fname
            if not path.exists():
                print(f"skip (missing): {fname}")
                continue
            if db.scalar(select(Document).where(Document.project_id == project.id, Document.filename == fname)):
                print(f"skip (already uploaded): {fname}")
                continue
            doc = store_upload(db, project, fname, path.read_bytes(), admin, doc_type=dtype)
            db.commit()
            imported += 1
            print(f"extracting {fname} ...", flush=True)
            process_document(doc.id)
            db.expire_all()
            doc = db.get(Document, doc.id)
            print(f"  -> {doc.status}: {doc.doc_type}, {len(doc.items)} lines, {len(doc.cost_lines)} cost lines"
                  f"{' ERROR ' + doc.error if doc.error else ''}")
            if args.approve and ok and doc.status == "pending_review":
                class _Req:  # minimal request stand-in for the audit IP
                    headers: dict = {}
                    client = None
                approve(doc.id, ReviewIn(comment="Baseline import of the R4 tender documents at system setup"),
                        _Req(), admin, db)
                print("  -> approved")
        if args.approve and imported:      # only on the first import, not on every restart
            from . import insights
            r = insights.run(db, project, admin, use_ai=True)
            print(f"insights: {r['rules']} rule findings, {r['ai']} AI findings")
    if creds:
        f = DATA_DIR / "initial-credentials.txt"
        f.write_text("Initial accounts (change these passwords after the first sign-in):\n" + "\n".join(creds) + "\n")
        os.chmod(f, 0o600)
        print("\nInitial accounts written to", f)
        for c in creds:
            print("  ", c)
    db.close()


if __name__ == "__main__":
    main()
