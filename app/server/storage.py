"""Uploaded-file storage.

Files always live under UPLOAD_DIR. When STORE_FILES_IN_DB is on (hosts without a persistent disk, such as
Render's free plan), each file is also saved in the database and written back to disk on first use after
a restart, so documents and logos survive redeploys.
"""
from __future__ import annotations

from pathlib import Path

from .config import STORE_FILES_IN_DB, UPLOAD_DIR
from .db import SessionLocal, StoredFile


def _key(path: Path | str) -> str:
    return "/".join(Path(path).parts[-2:])      # "<project id>/<file name>"


def save(dest: Path, data: bytes) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    if STORE_FILES_IN_DB:
        with SessionLocal() as db:
            row = db.get(StoredFile, _key(dest))
            if row:
                row.data = data
            else:
                db.add(StoredFile(key=_key(dest), data=data))
            db.commit()
    return dest


def ensure(path: Path | str | None) -> Path | None:
    """Return a local path for a stored file, restoring it from the database if the disk copy is gone."""
    if not path:
        return None
    p = Path(path)
    if p.exists():
        return p
    local = UPLOAD_DIR / _key(p)
    if local.exists():
        return local
    if STORE_FILES_IN_DB:
        with SessionLocal() as db:
            row = db.get(StoredFile, _key(p))
            if row:
                local.parent.mkdir(parents=True, exist_ok=True)
                local.write_bytes(row.data)
                return local
    return None

