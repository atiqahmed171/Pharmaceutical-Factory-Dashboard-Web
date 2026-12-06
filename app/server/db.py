"""Database models (SQLAlchemy 2). SQLite by default; any SQLAlchemy URL (e.g. PostgreSQL) via DATABASE_URL."""
from __future__ import annotations

import datetime as dt
import json
from typing import Any, Optional

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, create_engine,
                        event, select)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from .config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(conn, _):  # pragma: no cover - trivial
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


ROLES = ("admin", "estimator", "reviewer", "viewer")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default="viewer")
    password_hash: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    last_login: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(300))
    client: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="SAR")
    contract_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    # programme
    contractual_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    contractual_days_source: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    contractual_days_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    estimated_days: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    estimated_days_source: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    planned_start: Mapped[Optional[dt.date]] = mapped_column(nullable=True)
    planned_finish: Mapped[Optional[dt.date]] = mapped_column(nullable=True)
    actual_start: Mapped[Optional[dt.date]] = mapped_column(nullable=True)
    actual_finish: Mapped[Optional[dt.date]] = mapped_column(nullable=True)
    completion_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # commercial defaults used only when a document gives no overhead/profit split
    overhead_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    profit_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    budget: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    hours_per_day: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    built_up_area: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    buildings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)   # code -> name
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    logo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


DOC_TYPES = {
    "boq": "BOQ (Bill of Quantities)",
    "tender_workbook": "Priced tender workbook / cost estimate",
    "revised_boq": "Revised BOQ / addendum",
    "measured_quantities": "Measured (actual) quantities / take-off",
    "tender_spec": "Tender document / technical specification",
    "quotation": "Supplier / subcontractor quotation",
    "price_schedule": "Material pricing schedule",
    "cost_estimate": "Project cost estimate",
    "manhours": "Manpower / man-hour schedule",
    "programme": "Project programme / construction schedule",
    "contract": "Contract document / award letter",
    "client_comments": "Client comments / clarifications / PTCs",
    "submittal_plan": "Material submittal plan",
    "drawing": "Drawing",
    "other": "Other",
}

DOC_STATUSES = ("uploaded", "processing", "pending_review", "approved", "rejected", "superseded", "failed")


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    series_key: Mapped[str] = mapped_column(String(200), index=True)     # documents in one series are revisions
    revision_no: Mapped[int] = mapped_column(Integer, default=0)
    previous_id: Mapped[Optional[int]] = mapped_column(ForeignKey("documents.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    filename: Mapped[str] = mapped_column(String(300))
    stored_path: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    size: Mapped[int] = mapped_column(Integer)
    mime: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    doc_type: Mapped[str] = mapped_column(String(40), default="other")
    doc_type_source: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)   # user | ai | rules
    doc_type_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="uploaded", index=True)
    extraction_method: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    extracted: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)     # header info, duration, milestones...
    issues: Mapped[list[Any]] = mapped_column(JSON, default=list)             # document-level validation issues
    comparison: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)    # vs previous revision
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    uploaded_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    uploaded_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    processed_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    reviewed_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    review_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    items: Mapped[list["Item"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    cost_lines: Mapped[list["CostLine"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class Item(Base):
    """A BOQ / quotation / schedule line extracted from a document."""
    __tablename__ = "items"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    source_ref: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)   # sheet!row or page
    plot: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    building: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    floor: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    discipline: Mapped[Optional[str]] = mapped_column(String(60), nullable=True, index=True)
    division: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    section: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    item_code: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    unit: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    qty: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    unit_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)          # selling / quoted amount
    actual_qty: Mapped[Optional[float]] = mapped_column(Float, nullable=True)      # measured / adjusted qty
    actual_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    material: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    labour: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    equipment: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    subcontract: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    direct_cost: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    manhours: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    supplier: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    brand: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    issues: Mapped[list[Any]] = mapped_column(JSON, default=list)
    edited: Mapped[bool] = mapped_column(Boolean, default=False)

    document: Mapped[Document] = relationship(back_populates="items")


class CostLine(Base):
    """A summary cost line (bill / discipline / building level) with the direct-indirect-profit build-up."""
    __tablename__ = "cost_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    key: Mapped[str] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(300))
    plot: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    building: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    discipline: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    division: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    material: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    labour: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    equipment: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    subcontract: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    direct_cost: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    overhead: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    profit: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    selling: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    manhours: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    basis: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)   # how the line was obtained
    source_ref: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    issues: Mapped[list[Any]] = mapped_column(JSON, default=list)

    document: Mapped[Document] = relationship(back_populates="cost_lines")


class Milestone(Base):
    __tablename__ = "milestones"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    document_id: Mapped[Optional[int]] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(300))
    discipline: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    planned_date: Mapped[Optional[dt.date]] = mapped_column(nullable=True)
    actual_date: Mapped[Optional[dt.date]] = mapped_column(nullable=True)
    critical: Mapped[bool] = mapped_column(Boolean, default=False)
    source_ref: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)


class Insight(Base):
    __tablename__ = "insights"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    run_id: Mapped[str] = mapped_column(String(40), index=True)
    source: Mapped[str] = mapped_column(String(20))      # rules | ai
    category: Mapped[str] = mapped_column(String(60))
    severity: Mapped[str] = mapped_column(String(20))    # high | medium | low | info
    title: Mapped[str] = mapped_column(String(400))
    detail: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cost_impact: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    discipline: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    references: Mapped[list[Any]] = mapped_column(JSON, default=list)   # [{document_id, item_id, source_ref, text}]
    status: Mapped[str] = mapped_column(String(20), default="open")    # open | accepted | dismissed
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class StoredFile(Base):
    """Copy of an uploaded file, for hosts without a persistent disk. key = "<project id>/<file name>"."""
    __tablename__ = "stored_files"
    key: Mapped[str] = mapped_column(String(400), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    user_email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    project_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


def init_db() -> None:
    Base.metadata.create_all(engine)


def audit(db: Session, user: Optional[User], action: str, *, project_id: Optional[int] = None,
          entity: Optional[str] = None, entity_id: Optional[int] = None, detail: Optional[dict] = None,
          ip: Optional[str] = None) -> None:
    db.add(AuditLog(user_id=user.id if user else None, user_email=user.email if user else "system",
                    project_id=project_id, action=action, entity=entity, entity_id=entity_id,
                    detail=json.loads(json.dumps(detail or {}, default=str)), ip=ip))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


__all__ = ["engine", "SessionLocal", "Base", "User", "Project", "Document", "Item", "CostLine", "Milestone",
           "Insight", "AuditLog", "init_db", "audit", "get_db", "select", "now", "DOC_TYPES", "ROLES"]
