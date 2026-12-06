"""FastAPI application: REST API + the built web UI."""
from __future__ import annotations

import os
import datetime as dt
import hashlib
import io
import logging
import re
import shutil
import sqlite3
import zipfile
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import calc, insights as insights_mod, reports, storage
from .auth import (COOKIE, PERMISSIONS, can, current_user, hash_password, make_token, record_fail, require, throttle,
                   verify_password)
from .config import BACKUP_DIR, COOKIE_SECURE, DATABASE_URL, MAX_UPLOAD_MB, TOKEN_HOURS, UPLOAD_DIR, WEB_DIST, ai_available
from .db import (DOC_TYPES, ROLES, AuditLog, CostLine, Document, Insight, Item, Milestone, Project, SessionLocal, User,
                 audit, get_db, init_db, now)
from .disciplines import DISCIPLINES
from .extract.pipeline import ALLOWED_EXT, process_document, series_key_for
from .validate import find_duplicates, validate_cost_line, validate_item

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")

# documents processed at once; 1 on small (512 MB) hosting plans
executor = ThreadPoolExecutor(max_workers=max(1, int(os.environ.get("EXTRACT_WORKERS", "2"))), thread_name_prefix="extract")


def submit(doc_id: int) -> None:
    executor.submit(process_document, doc_id)


@asynccontextmanager
async def lifespan(_app):
    _startup()
    yield


def _startup() -> None:
    init_db()
    db = SessionLocal()
    try:
        for d in db.scalars(select(Document).where(Document.status.in_(("uploaded", "processing")))).all():
            submit(d.id)
    finally:
        db.close()


app = FastAPI(title="Project Cost Management Platform", version="2.0.0", lifespan=lifespan)


@app.middleware("http")
async def csrf_guard(request: Request, call_next):
    # cookie-authenticated state changes must come from our own JS (custom header can't be sent cross-site)
    if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS") \
            and request.url.path != "/api/auth/login" and request.cookies.get(COOKIE) \
            and request.headers.get("x-requested-with") != "pcm":
        return JSONResponse({"detail": "Missing X-Requested-With header"}, status_code=403)
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    return resp


def ip(request: Request) -> str:
    return (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "")).split(",")[0][:64]


def get_project(db: Session, pid: int) -> Project:
    p = db.get(Project, pid)
    if not p:
        raise HTTPException(404, "Project not found")
    return p


def get_doc(db: Session, doc_id: int) -> Document:
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    return d


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "active": u.active,
            "must_change_password": u.must_change_password, "last_login": u.last_login,
            "permissions": sorted(PERMISSIONS.get(u.role, set()))}


# ------------------------------------------------------------------ meta / auth
@app.get("/api/health")
def health():
    return {"ok": True, "ai": ai_available(), "db": DATABASE_URL.split(":")[0]}


@app.get("/api/meta")
def meta(user: User = Depends(current_user)):
    return {"doc_types": DOC_TYPES, "disciplines": DISCIPLINES, "roles": ROLES, "ai_available": ai_available(),
            "allowed_extensions": sorted(ALLOWED_EXT), "max_upload_mb": MAX_UPLOAD_MB}


class LoginIn(BaseModel):
    email: str
    password: str


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    key = f"{ip(request)}|{body.email.lower()}"
    throttle(key)
    u = db.scalar(select(User).where(func.lower(User.email) == body.email.lower().strip()))
    if not u or not u.active or not verify_password(body.password, u.password_hash):
        record_fail(key)
        audit(db, None, "auth.login_failed", detail={"email": body.email[:200]}, ip=ip(request))
        db.commit()
        raise HTTPException(401, "Wrong email or password")
    u.last_login = now()
    audit(db, u, "auth.login", ip=ip(request))
    db.commit()
    resp = JSONResponse(jsonable_encoder(user_out(u)))
    resp.set_cookie(COOKIE, make_token(u), httponly=True, samesite="lax", secure=COOKIE_SECURE,
                    max_age=TOKEN_HOURS * 3600, path="/")
    return resp


@app.post("/api/auth/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE, path="/")
    return resp


@app.get("/api/auth/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10)


@app.post("/api/auth/password")
def change_password(body: PasswordIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    u = db.get(User, user.id)
    if not verify_password(body.current_password, u.password_hash):
        raise HTTPException(400, "Current password is wrong")
    u.password_hash = hash_password(body.new_password)
    u.must_change_password = False
    audit(db, u, "auth.password_changed", ip=ip(request))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ users (admin)
class UserIn(BaseModel):
    email: EmailStr
    name: str
    role: str
    password: str = Field(min_length=10)


class UserPatch(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=10)


@app.get("/api/users")
def list_users(user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.id)).all()]


@app.post("/api/users")
def create_user(body: UserIn, request: Request, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    if body.role not in ROLES:
        raise HTTPException(400, f"Role must be one of {ROLES}")
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(400, "A user with this email exists")
    u = User(email=body.email.lower(), name=body.name, role=body.role, password_hash=hash_password(body.password),
             must_change_password=True)
    db.add(u)
    db.flush()
    audit(db, user, "user.created", entity="user", entity_id=u.id, detail={"email": u.email, "role": u.role}, ip=ip(request))
    db.commit()
    return user_out(u)


@app.patch("/api/users/{uid}")
def update_user(uid: int, body: UserPatch, request: Request, user: User = Depends(require("admin")),
                db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    changes = body.model_dump(exclude_unset=True)
    if "role" in changes and changes["role"] not in ROLES:
        raise HTTPException(400, f"Role must be one of {ROLES}")
    if u.id == user.id and (changes.get("active") is False or changes.get("role", "admin") != "admin"):
        raise HTTPException(400, "You cannot demote or disable your own account")
    if "password" in changes:
        u.password_hash = hash_password(changes.pop("password"))
        u.must_change_password = True
        changes["password"] = "reset"
    for k, v in changes.items():
        if k != "password":
            setattr(u, k, v)
    audit(db, user, "user.updated", entity="user", entity_id=u.id, detail=changes, ip=ip(request))
    db.commit()
    return user_out(u)


# ------------------------------------------------------------------ projects
def project_out(p: Project) -> dict:
    return {c.name: getattr(p, c.name) for c in Project.__table__.columns}


class ProjectIn(BaseModel):
    code: str
    name: str
    client: Optional[str] = None
    location: Optional[str] = None
    currency: str = "SAR"
    contractual_days: Optional[int] = None
    contractual_days_source: Optional[str] = None
    buildings: dict[str, str] = {}


class ProjectPatch(BaseModel):
    name: Optional[str] = None
    client: Optional[str] = None
    location: Optional[str] = None
    currency: Optional[str] = None
    contract_type: Optional[str] = None
    contractual_days: Optional[int] = None
    contractual_days_source: Optional[str] = None
    contractual_days_verified: Optional[bool] = None
    estimated_days: Optional[float] = None
    estimated_days_source: Optional[str] = None
    planned_start: Optional[dt.date] = None
    planned_finish: Optional[dt.date] = None
    actual_start: Optional[dt.date] = None
    actual_finish: Optional[dt.date] = None
    completion_pct: Optional[float] = Field(default=None, ge=0, le=100)
    overhead_pct: Optional[float] = None
    profit_pct: Optional[float] = None
    budget: Optional[float] = None
    hours_per_day: Optional[float] = None
    built_up_area: Optional[float] = None
    buildings: Optional[dict[str, str]] = None
    notes: Optional[str] = None


@app.get("/api/projects")
def list_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    out = []
    for p in db.scalars(select(Project).order_by(Project.id)).all():
        n = db.scalar(select(func.count(Document.id)).where(Document.project_id == p.id))
        out.append(project_out(p) | {"documents": n})
    return out


@app.post("/api/projects")
def create_project(body: ProjectIn, request: Request, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    if db.scalar(select(Project).where(Project.code == body.code)):
        raise HTTPException(400, "Project code exists")
    p = Project(**body.model_dump())
    db.add(p)
    db.flush()
    audit(db, user, "project.created", project_id=p.id, entity="project", entity_id=p.id, detail=body.model_dump(), ip=ip(request))
    db.commit()
    return project_out(p)


@app.get("/api/projects/{pid}")
def project_detail(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return project_out(get_project(db, pid))


@app.patch("/api/projects/{pid}")
def update_project(pid: int, body: ProjectPatch, request: Request, user: User = Depends(require("programme")),
                   db: Session = Depends(get_db)):
    p = get_project(db, pid)
    changes = body.model_dump(exclude_unset=True)
    commercial = {"overhead_pct", "profit_pct", "budget", "contractual_days", "contractual_days_verified", "name",
                  "code", "currency", "buildings"}
    if commercial & changes.keys() and not can(user, "approve"):
        raise HTTPException(403, "Only reviewers and admins can change contractual or commercial settings")
    before = {k: getattr(p, k) for k in changes}
    for k, v in changes.items():
        setattr(p, k, v)
    audit(db, user, "project.updated", project_id=p.id, entity="project", entity_id=p.id,
          detail={"before": before, "after": changes}, ip=ip(request))
    db.commit()
    return project_out(p)


@app.post("/api/projects/{pid}/logo")
async def upload_logo(pid: int, request: Request, file: UploadFile = File(...), user: User = Depends(require("admin")),
                      db: Session = Depends(get_db)):
    p = get_project(db, pid)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg"):
        raise HTTPException(400, "Logo must be PNG or JPG")
    dest = UPLOAD_DIR / str(pid) / f"logo{ext}"
    storage.save(dest, await file.read())
    p.logo_path = str(dest)
    audit(db, user, "project.logo", project_id=pid, ip=ip(request))
    db.commit()
    return {"ok": True}


@app.get("/api/projects/{pid}/logo")
def get_logo(pid: int, db: Session = Depends(get_db)):
    p = get_project(db, pid)
    logo = storage.ensure(p.logo_path)
    if not logo:
        raise HTTPException(404, "No logo")
    return FileResponse(logo, headers={"Cache-Control": "max-age=3600"})


# ------------------------------------------------------------------ dashboard
def filters(plot: Optional[str] = None, building: Optional[str] = None, discipline: Optional[str] = None,
            division: Optional[str] = None, doc_type: Optional[str] = None,
            cost_category: Optional[str] = None) -> calc.Filters:
    return calc.Filters(plot or None, building or None, discipline or None, division or None, doc_type or None,
                        cost_category or None)


@app.get("/api/projects/{pid}/dashboard")
def get_dashboard(pid: int, f: calc.Filters = Depends(filters), user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    return calc.dashboard(db, get_project(db, pid), f)


@app.get("/api/projects/{pid}/quantities")
def get_quantities(pid: int, f: calc.Filters = Depends(filters), user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    return calc.quantity_analysis(db, get_project(db, pid), f)


@app.get("/api/projects/{pid}/cost-lines")
def get_cost_lines(pid: int, f: calc.Filters = Depends(filters), user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    lines, _, _, _ = calc.gather(db, get_project(db, pid))
    return [l for l in lines if f.match(l)]


@app.get("/api/projects/{pid}/items")
def search_items(pid: int, q: Optional[str] = None, page: int = 1, size: int = Query(100, le=1000),
                 sort: str = "amount", desc: bool = True, f: calc.Filters = Depends(filters),
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    _, items, _, _ = calc.gather(db, get_project(db, pid))
    rows = [i for i in items if f.match(i)]
    if q:
        ql = q.lower()
        rows = [i for i in rows if ql in (i["description"] or "").lower() or ql in (i["item_code"] or "").lower()
                or ql in (i["source_ref"] or "").lower()]
    if rows and sort in rows[0]:
        rows.sort(key=lambda i: (i[sort] is None, i[sort] if i[sort] is not None else 0), reverse=desc)
        if desc:  # keep None last
            rows = [r for r in rows if r[sort] is not None] + [r for r in rows if r[sort] is None]
    return {"total": len(rows), "page": page, "size": size, "rows": rows[(page - 1) * size: page * size]}


# ------------------------------------------------------------------ documents
def doc_out(d: Document, db: Session, full: bool = False) -> dict:
    n_items = db.scalar(select(func.count(Item.id)).where(Item.document_id == d.id))
    n_lines = db.scalar(select(func.count(CostLine.id)).where(CostLine.document_id == d.id))
    out = {c.name: getattr(d, c.name) for c in Document.__table__.columns
           if c.name not in ("stored_path", "extracted", "comparison", "issues")}
    out.update(doc_type_label=DOC_TYPES.get(d.doc_type, d.doc_type), item_count=n_items, cost_line_count=n_lines,
               issue_count=len(d.issues or []),
               has_comparison=bool(d.comparison), uploaded_by_name=_uname(db, d.uploaded_by),
               reviewed_by_name=_uname(db, d.reviewed_by))
    if full:
        out.update(extracted=d.extracted, issues=d.issues, comparison=d.comparison)
        out["revisions"] = [{"id": r.id, "revision_no": r.revision_no, "status": r.status, "title": r.title,
                             "uploaded_at": r.uploaded_at}
                            for r in db.scalars(select(Document).where(Document.project_id == d.project_id,
                                                                       Document.series_key == d.series_key)
                                                .order_by(Document.revision_no)).all()]
        sums = db.execute(select(func.sum(Item.amount), func.sum(Item.direct_cost), func.sum(Item.qty))
                          .where(Item.document_id == d.id)).one()
        out["totals"] = {"amount": sums[0], "direct_cost": sums[1], "qty": sums[2]}
        out["item_issue_counts"] = {}
        for (iss,) in db.execute(select(Item.issues).where(Item.document_id == d.id)).all():
            for x in iss or []:
                out["item_issue_counts"][x.get("code")] = out["item_issue_counts"].get(x.get("code"), 0) + 1
    return out


_unames: dict[int, str] = {}


def _uname(db: Session, uid: Optional[int]) -> Optional[str]:
    if not uid:
        return None
    if uid not in _unames:
        u = db.get(User, uid)
        _unames[uid] = u.name if u else str(uid)
    return _unames[uid]


@app.get("/api/projects/{pid}/documents")
def list_documents(pid: int, status: Optional[str] = None, doc_type: Optional[str] = None, q: Optional[str] = None,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_project(db, pid)
    stmt = select(Document).where(Document.project_id == pid)
    if status:
        stmt = stmt.where(Document.status == status)
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    if q:
        stmt = stmt.where(or_(Document.title.ilike(f"%{q}%"), Document.filename.ilike(f"%{q}%")))
    return [doc_out(d, db) for d in db.scalars(stmt.order_by(Document.id.desc())).all()]


def _safe_name(name: str) -> str:
    name = Path(name).name
    return re.sub(r"[^\w.\- ()]+", "_", name)[:150] or "file"


def store_upload(db: Session, project: Project, filename: str, data: bytes, user: Optional[User], *,
                 doc_type: Optional[str] = None, title: Optional[str] = None,
                 revision_of: Optional[int] = None) -> Document:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"{filename}: file type {ext or '(none)'} is not supported")
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"{filename}: larger than {MAX_UPLOAD_MB} MB")
    sha = hashlib.sha256(data).hexdigest()
    dest = UPLOAD_DIR / str(project.id) / f"{sha[:16]}_{_safe_name(filename)}"
    if not storage.ensure(dest):
        storage.save(dest, data)
    if revision_of:
        prev = db.get(Document, revision_of)
        if not prev or prev.project_id != project.id:
            raise HTTPException(400, "The document to revise was not found in this project")
        series = prev.series_key
    else:
        series = series_key_for(filename)
    same = db.scalars(select(Document).where(Document.project_id == project.id, Document.series_key == series)
                      .order_by(Document.revision_no.desc())).all()
    previous = next((d for d in same if d.status == "approved"), None) or next(
        (d for d in same if d.status not in ("rejected", "failed")), None)
    doc = Document(project_id=project.id, series_key=series, revision_no=(same[0].revision_no + 1) if same else 0,
                   previous_id=previous.id if previous else None, title=(title or Path(filename).stem)[:300],
                   filename=_safe_name(filename), stored_path=str(dest), sha256=sha, size=len(data),
                   mime=None, doc_type=doc_type or "other", doc_type_source="user" if doc_type else None,
                   status="uploaded", uploaded_by=user.id if user else None)
    dup = db.scalar(select(Document).where(Document.project_id == project.id, Document.sha256 == sha))
    db.add(doc)
    db.flush()
    if dup:
        doc.issues = [{"severity": "warning", "code": "duplicate_file",
                       "message": f"An identical file was already uploaded as document #{dup.id} ({dup.title})."}]
    audit(db, user, "document.uploaded", project_id=project.id, entity="document", entity_id=doc.id,
          detail={"filename": filename, "size": len(data), "sha256": sha, "series": series,
                  "revision_no": doc.revision_no, "previous_id": doc.previous_id})
    return doc


@app.post("/api/projects/{pid}/documents")
async def upload_documents(pid: int, request: Request, files: list[UploadFile] = File(...),
                           doc_type: Optional[str] = Form(None), revision_of: Optional[int] = Form(None),
                           user: User = Depends(require("upload")), db: Session = Depends(get_db)):
    p = get_project(db, pid)
    if doc_type and doc_type not in DOC_TYPES:
        raise HTTPException(400, "Unknown document type")
    if revision_of and len(files) != 1:
        raise HTTPException(400, "Upload one file at a time when marking a revision")
    created = []
    for f in files:
        data = await f.read()
        d = store_upload(db, p, f.filename or "upload", data, user, doc_type=doc_type, revision_of=revision_of)
        created.append(d)
    db.commit()
    for d in created:
        submit(d.id)
    return [doc_out(d, db) for d in created]


@app.get("/api/documents/{doc_id}")
def document_detail(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return doc_out(get_doc(db, doc_id), db, full=True)


@app.get("/api/documents/{doc_id}/file")
def document_file(doc_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_doc(db, doc_id)
    audit(db, user, "document.downloaded", project_id=d.project_id, entity="document", entity_id=d.id, ip=ip(request))
    db.commit()
    path = storage.ensure(d.stored_path)
    if not path:
        raise HTTPException(404, "The stored file is missing")
    return FileResponse(path, filename=d.filename)


def item_out(i: Item) -> dict:
    return {c.name: getattr(i, c.name) for c in Item.__table__.columns}


def line_out(c: CostLine) -> dict:
    return {k.name: getattr(c, k.name) for k in CostLine.__table__.columns}


@app.get("/api/documents/{doc_id}/items")
def document_items(doc_id: int, page: int = 1, size: int = Query(200, le=2000), issues_only: bool = False,
                   q: Optional[str] = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_doc(db, doc_id)
    stmt = select(Item).where(Item.document_id == doc_id).order_by(Item.seq)
    rows = db.scalars(stmt).all()
    if issues_only:
        rows = [r for r in rows if r.issues]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in (r.description or "").lower() or ql in (r.item_code or "").lower()]
    return {"total": len(rows), "rows": [item_out(r) for r in rows[(page - 1) * size: page * size]]}


@app.get("/api/documents/{doc_id}/cost-lines")
def document_lines(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_doc(db, doc_id)
    return [line_out(c) for c in db.scalars(select(CostLine).where(CostLine.document_id == doc_id).order_by(CostLine.id)).all()]


EDITABLE_ITEM = {"plot", "building", "floor", "discipline", "division", "section", "item_code", "description", "unit",
                 "qty", "unit_rate", "amount", "actual_qty", "actual_amount", "material", "labour", "equipment",
                 "subcontract", "direct_cost", "manhours", "supplier", "brand"}
EDITABLE_LINE = {"label", "plot", "building", "discipline", "division", "material", "labour", "equipment",
                 "subcontract", "direct_cost", "overhead", "profit", "selling", "manhours"}


class EditIn(BaseModel):
    changes: dict[str, Any]
    reason: Optional[str] = None


def _check_editable(doc: Document, user: User, reason: Optional[str]) -> bool:
    """Return True when this is an authorised override of approved data."""
    if doc.status in ("pending_review", "failed"):
        if not can(user, "edit_extraction"):
            raise HTTPException(403, "Your role cannot edit extracted data")
        return False
    if doc.status in ("approved", "superseded"):
        if not can(user, "override"):
            raise HTTPException(403, "Approved records are locked. Only an admin can make an authorised correction.")
        if not reason or len(reason.strip()) < 5:
            raise HTTPException(400, "Give a reason for changing an approved record")
        return True
    raise HTTPException(409, f"Document is {doc.status}; it cannot be edited now")


@app.patch("/api/items/{item_id}")
def edit_item(item_id: int, body: EditIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    it = db.get(Item, item_id)
    if not it:
        raise HTTPException(404, "Item not found")
    doc = it.document
    override = _check_editable(doc, user, body.reason)
    bad = set(body.changes) - EDITABLE_ITEM
    if bad:
        raise HTTPException(400, f"Fields not editable: {sorted(bad)}")
    if "discipline" in body.changes and body.changes["discipline"] not in (None, *DISCIPLINES):
        raise HTTPException(400, "Unknown discipline")
    before = {k: getattr(it, k) for k in body.changes}
    for k, v in body.changes.items():
        setattr(it, k, v if v != "" else None)
    it.edited = True
    rec = {c: getattr(it, c) for c in EDITABLE_ITEM}
    it.issues = validate_item(rec)
    audit(db, user, "item.override" if override else "item.edited", project_id=doc.project_id, entity="item",
          entity_id=it.id, detail={"document_id": doc.id, "before": before, "after": body.changes,
                                   "reason": body.reason}, ip=ip(request))
    db.commit()
    return item_out(it)


@app.post("/api/documents/{doc_id}/items")
def add_item(doc_id: int, body: EditIn, request: Request, user: User = Depends(require("edit_extraction")),
             db: Session = Depends(get_db)):
    doc = get_doc(db, doc_id)
    if doc.status != "pending_review":
        raise HTTPException(409, "Lines can only be added while the document is pending review")
    vals = {k: v for k, v in body.changes.items() if k in EDITABLE_ITEM}
    seq = (db.scalar(select(func.max(Item.seq)).where(Item.document_id == doc_id)) or 0) + 1
    it = Item(document_id=doc_id, project_id=doc.project_id, seq=seq, source_ref="manual", edited=True,
              description=vals.pop("description", "") or "", **vals)
    it.issues = validate_item({c: getattr(it, c) for c in EDITABLE_ITEM})
    db.add(it)
    db.flush()
    audit(db, user, "item.added", project_id=doc.project_id, entity="item", entity_id=it.id,
          detail={"document_id": doc_id, "values": body.changes}, ip=ip(request))
    db.commit()
    return item_out(it)


@app.delete("/api/items/{item_id}")
def delete_item(item_id: int, request: Request, user: User = Depends(require("edit_extraction")), db: Session = Depends(get_db)):
    it = db.get(Item, item_id)
    if not it:
        raise HTTPException(404, "Item not found")
    if it.document.status != "pending_review":
        raise HTTPException(409, "Only lines of documents pending review can be deleted")
    audit(db, user, "item.deleted", project_id=it.project_id, entity="item", entity_id=it.id,
          detail={"document_id": it.document_id, "values": item_out(it)}, ip=ip(request))
    db.delete(it)
    db.commit()
    return {"ok": True}


@app.patch("/api/cost-lines/{line_id}")
def edit_line(line_id: int, body: EditIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(CostLine, line_id)
    if not c:
        raise HTTPException(404, "Cost line not found")
    override = _check_editable(c.document, user, body.reason)
    bad = set(body.changes) - EDITABLE_LINE
    if bad:
        raise HTTPException(400, f"Fields not editable: {sorted(bad)}")
    before = {k: getattr(c, k) for k in body.changes}
    for k, v in body.changes.items():
        setattr(c, k, v if v != "" else None)
    c.issues = validate_cost_line({k.name: getattr(c, k.name) for k in CostLine.__table__.columns})
    audit(db, user, "cost_line.override" if override else "cost_line.edited", project_id=c.project_id,
          entity="cost_line", entity_id=c.id, detail={"document_id": c.document_id, "before": before,
                                                      "after": body.changes, "reason": body.reason}, ip=ip(request))
    db.commit()
    return line_out(c)


class DocPatch(BaseModel):
    title: Optional[str] = None
    doc_type: Optional[str] = None
    extracted: Optional[dict[str, Any]] = None


@app.patch("/api/documents/{doc_id}")
def edit_document(doc_id: int, body: DocPatch, request: Request, user: User = Depends(require("edit_extraction")),
                  db: Session = Depends(get_db)):
    d = get_doc(db, doc_id)
    if d.status not in ("pending_review", "failed", "uploaded"):
        raise HTTPException(409, "Only documents pending review can be changed")
    ch = body.model_dump(exclude_unset=True)
    if "doc_type" in ch:
        if ch["doc_type"] not in DOC_TYPES:
            raise HTTPException(400, "Unknown document type")
        d.doc_type, d.doc_type_source = ch["doc_type"], "user"
    if "title" in ch:
        d.title = ch["title"][:300]
    if "extracted" in ch:
        allowed = {"duration_days", "duration_text", "start_date", "finish_date", "plot_number", "project_name",
                   "supplier", "milestones", "building", "discipline"}
        d.extracted = {**(d.extracted or {}), **{k: v for k, v in ch["extracted"].items() if k in allowed}}
    audit(db, user, "document.edited", project_id=d.project_id, entity="document", entity_id=d.id, detail=ch, ip=ip(request))
    db.commit()
    return doc_out(d, db, full=True)


@app.post("/api/documents/{doc_id}/reprocess")
def reprocess(doc_id: int, request: Request, user: User = Depends(require("upload")), db: Session = Depends(get_db)):
    d = get_doc(db, doc_id)
    if d.status in ("approved", "superseded"):
        raise HTTPException(409, "Approved documents are not re-extracted; upload a new revision instead")
    d.status = "uploaded"
    audit(db, user, "document.reprocess", project_id=d.project_id, entity="document", entity_id=d.id, ip=ip(request))
    db.commit()
    submit(d.id)
    return doc_out(d, db)


class ReviewIn(BaseModel):
    comment: Optional[str] = None
    apply_programme: bool = True


def _parse_date(v: Any) -> Optional[dt.date]:
    if not v:
        return None
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


@app.post("/api/documents/{doc_id}/approve")
def approve(doc_id: int, body: ReviewIn, request: Request, user: User = Depends(require("approve")),
            db: Session = Depends(get_db)):
    d = get_doc(db, doc_id)
    if d.status != "pending_review":
        raise HTTPException(409, f"Document is {d.status}; only documents pending review can be approved")
    errors = sum(1 for i in d.items for x in (i.issues or []) if x.get("severity") == "error")
    d.status = "approved"
    d.reviewed_by, d.reviewed_at, d.review_comment = user.id, now(), body.comment
    superseded = []
    for o in db.scalars(select(Document).where(Document.project_id == d.project_id, Document.series_key == d.series_key,
                                               Document.id != d.id, Document.status == "approved")).all():
        o.status = "superseded"
        superseded.append(o.id)
    applied: dict[str, Any] = {}
    if body.apply_programme:
        p = get_project(db, d.project_id)
        ex = d.extracted or {}
        if ex.get("duration_days"):
            if d.doc_type == "contract":
                applied["contractual_days"] = (p.contractual_days, int(ex["duration_days"]))
                p.contractual_days = int(ex["duration_days"])
                p.contractual_days_source = f"{d.title} (document #{d.id})"
                p.contractual_days_verified = True
            else:
                applied["estimated_days"] = (p.estimated_days, ex["duration_days"])
                p.estimated_days = float(ex["duration_days"])
                p.estimated_days_source = f"{d.title} (document #{d.id}): {ex.get('duration_text') or ''}".strip()
        for fld, key in (("planned_start", "start_date"), ("planned_finish", "finish_date")):
            v = _parse_date(ex.get(key))
            if v and d.doc_type in ("programme", "contract"):
                applied[fld] = (getattr(p, fld), v)
                setattr(p, fld, v)
        for m in ex.get("milestones") or []:
            db.add(Milestone(project_id=d.project_id, document_id=d.id, name=str(m.get("name"))[:300],
                             discipline=m.get("discipline"), planned_date=_parse_date(m.get("planned_date")),
                             actual_date=_parse_date(m.get("actual_date")), critical=bool(m.get("critical")),
                             source_ref=f"{d.title} {m.get('source_ref') or ''}"[:200]))
        if ex.get("overhead_pct") is not None and p.overhead_pct is None:
            applied["overhead_pct"] = (None, ex["overhead_pct"])
            p.overhead_pct = ex["overhead_pct"]
        if ex.get("profit_pct") is not None and p.profit_pct is None:
            applied["profit_pct"] = (None, ex["profit_pct"])
            p.profit_pct = ex["profit_pct"]
    audit(db, user, "document.approved", project_id=d.project_id, entity="document", entity_id=d.id,
          detail={"comment": body.comment, "superseded": superseded, "open_errors": errors,
                  "programme_updates": applied}, ip=ip(request))
    db.commit()
    return doc_out(d, db, full=True)


@app.post("/api/documents/{doc_id}/reject")
def reject(doc_id: int, body: ReviewIn, request: Request, user: User = Depends(require("approve")),
           db: Session = Depends(get_db)):
    d = get_doc(db, doc_id)
    if d.status not in ("pending_review", "failed"):
        raise HTTPException(409, f"Document is {d.status}")
    if not body.comment:
        raise HTTPException(400, "Give a reason for rejecting")
    d.status = "rejected"
    d.reviewed_by, d.reviewed_at, d.review_comment = user.id, now(), body.comment
    audit(db, user, "document.rejected", project_id=d.project_id, entity="document", entity_id=d.id,
          detail={"comment": body.comment}, ip=ip(request))
    db.commit()
    return doc_out(d, db)


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: int, request: Request, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    d = get_doc(db, doc_id)
    if d.status in ("approved", "superseded"):
        raise HTTPException(409, "Approved and historical revisions are kept permanently and cannot be deleted")
    audit(db, user, "document.deleted", project_id=d.project_id, entity="document", entity_id=d.id,
          detail={"title": d.title, "filename": d.filename, "status": d.status}, ip=ip(request))
    for x in db.scalars(select(Document).where(Document.previous_id == d.id)).all():
        x.previous_id = d.previous_id
    db.delete(d)
    db.commit()
    return {"ok": True}


@app.get("/api/projects/{pid}/revisions")
def revisions(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_project(db, pid)
    docs = db.scalars(select(Document).where(Document.project_id == pid).order_by(Document.series_key, Document.revision_no)).all()
    series: dict[str, list] = {}
    for d in docs:
        series.setdefault(d.series_key, []).append({
            "id": d.id, "title": d.title, "revision_no": d.revision_no, "status": d.status, "doc_type": d.doc_type,
            "uploaded_at": d.uploaded_at, "previous_id": d.previous_id,
            "comparison_summary": (d.comparison or {}).get("summary")})
    return [{"series_key": k, "documents": v} for k, v in series.items() if len(v) > 1] + \
           [{"series_key": k, "documents": v} for k, v in series.items() if len(v) == 1]


# ------------------------------------------------------------------ insights
@app.get("/api/projects/{pid}/insights")
def list_insights(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_project(db, pid)
    rows = db.scalars(select(Insight).where(Insight.project_id == pid).order_by(Insight.id)).all()
    return {"ai_available": ai_available(), "rows": [insights_mod.as_dict(i) for i in rows]}


@app.post("/api/projects/{pid}/insights/run")
def run_insights(pid: int, use_ai: bool = True, user: User = Depends(require("insights")), db: Session = Depends(get_db)):
    return insights_mod.run(db, get_project(db, pid), user, use_ai)


class InsightPatch(BaseModel):
    status: str


@app.patch("/api/insights/{iid}")
def update_insight(iid: int, body: InsightPatch, request: Request, user: User = Depends(require("approve")),
                   db: Session = Depends(get_db)):
    i = db.get(Insight, iid)
    if not i:
        raise HTTPException(404, "Insight not found")
    if body.status not in ("open", "accepted", "dismissed"):
        raise HTTPException(400, "Bad status")
    audit(db, user, "insight.status", project_id=i.project_id, entity="insight", entity_id=i.id,
          detail={"from": i.status, "to": body.status, "title": i.title}, ip=ip(request))
    i.status = body.status
    db.commit()
    return insights_mod.as_dict(i)


# ------------------------------------------------------------------ milestones
class MilestoneIn(BaseModel):
    name: str
    discipline: Optional[str] = None
    planned_date: Optional[dt.date] = None
    actual_date: Optional[dt.date] = None
    critical: bool = False
    source_ref: Optional[str] = None


@app.post("/api/projects/{pid}/milestones")
def add_milestone(pid: int, body: MilestoneIn, request: Request, user: User = Depends(require("programme")),
                  db: Session = Depends(get_db)):
    get_project(db, pid)
    m = Milestone(project_id=pid, **body.model_dump())
    db.add(m)
    db.flush()
    audit(db, user, "milestone.added", project_id=pid, entity="milestone", entity_id=m.id, detail=body.model_dump(), ip=ip(request))
    db.commit()
    return {"id": m.id}


@app.patch("/api/milestones/{mid}")
def edit_milestone(mid: int, body: MilestoneIn, request: Request, user: User = Depends(require("programme")),
                   db: Session = Depends(get_db)):
    m = db.get(Milestone, mid)
    if not m:
        raise HTTPException(404, "Milestone not found")
    before = {k: getattr(m, k) for k in body.model_dump()}
    for k, v in body.model_dump().items():
        setattr(m, k, v)
    audit(db, user, "milestone.edited", project_id=m.project_id, entity="milestone", entity_id=m.id,
          detail={"before": before, "after": body.model_dump()}, ip=ip(request))
    db.commit()
    return {"ok": True}


@app.delete("/api/milestones/{mid}")
def delete_milestone(mid: int, request: Request, user: User = Depends(require("programme")), db: Session = Depends(get_db)):
    m = db.get(Milestone, mid)
    if not m:
        raise HTTPException(404, "Milestone not found")
    audit(db, user, "milestone.deleted", project_id=m.project_id, entity="milestone", entity_id=m.id,
          detail={"name": m.name}, ip=ip(request))
    db.delete(m)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ audit, exports, backup
@app.get("/api/audit")
def audit_log(project_id: Optional[int] = None, action: Optional[str] = None, page: int = 1,
              size: int = Query(100, le=500), user: User = Depends(require("approve")), db: Session = Depends(get_db)):
    stmt = select(AuditLog)
    if project_id:
        stmt = stmt.where(or_(AuditLog.project_id == project_id, AuditLog.project_id.is_(None)))
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).offset((page - 1) * size).limit(size)).all()
    return {"total": total, "rows": [{c.name: getattr(r, c.name) for c in AuditLog.__table__.columns} for r in rows]}


def _fname(p: Project, ext: str) -> str:
    return f"{re.sub(r'[^A-Za-z0-9]+', '-', p.code)}-cost-report-{dt.date.today():%Y%m%d}.{ext}"


@app.get("/api/projects/{pid}/export.xlsx")
def export_xlsx(pid: int, request: Request, f: calc.Filters = Depends(filters), user: User = Depends(require("export")),
                db: Session = Depends(get_db)):
    p = get_project(db, pid)
    data = reports.excel_report(db, p, f)
    audit(db, user, "export.excel", project_id=pid, detail=f.__dict__, ip=ip(request))
    db.commit()
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{_fname(p, "xlsx")}"'})


@app.get("/api/projects/{pid}/export.pdf")
def export_pdf(pid: int, request: Request, f: calc.Filters = Depends(filters), user: User = Depends(require("export")),
               db: Session = Depends(get_db)):
    p = get_project(db, pid)
    data = reports.pdf_report(db, p, f)
    audit(db, user, "export.pdf", project_id=pid, detail=f.__dict__, ip=ip(request))
    db.commit()
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{_fname(p, "pdf")}"'})


@app.get("/api/admin/backup")
def backup(request: Request, include_files: bool = True, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    """Consistent snapshot of the database (SQLite online backup) plus uploaded files, as a zip."""
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        if DATABASE_URL.startswith("sqlite:///"):
            src_path = DATABASE_URL.replace("sqlite:///", "")
            snap = BACKUP_DIR / f"app-{stamp}.db"
            with sqlite3.connect(src_path) as src, sqlite3.connect(snap) as dst:
                src.backup(dst)
            z.write(snap, "app.db")
            snap.unlink(missing_ok=True)
        else:
            z.writestr("README.txt", "Database is external (PostgreSQL): back it up with pg_dump or your provider's "
                                     "backups. Uploaded files are included here.")
        if include_files:
            for d in db.scalars(select(Document)).all():      # restore any file only kept in the database
                storage.ensure(d.stored_path)
            for f in UPLOAD_DIR.rglob("*"):
                if f.is_file():
                    z.write(f, f"uploads/{f.relative_to(UPLOAD_DIR)}")
    audit(db, user, "admin.backup", detail={"include_files": include_files}, ip=ip(request))
    db.commit()
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="backup-{stamp}.zip"'})


# ------------------------------------------------------------------ web UI
if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        f = WEB_DIST / path
        if path and f.is_file() and WEB_DIST in f.resolve().parents:
            return FileResponse(f)
        return FileResponse(WEB_DIST / "index.html", headers={"Cache-Control": "no-cache"})
