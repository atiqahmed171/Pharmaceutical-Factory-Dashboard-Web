"""Runtime configuration, read from environment variables."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent          # app/
REPO_ROOT = APP_DIR.parent

DATA_DIR = Path(os.environ.get("DATA_DIR", APP_DIR / "data")).resolve()
UPLOAD_DIR = DATA_DIR / "uploads"
BACKUP_DIR = DATA_DIR / "backups"
for d in (DATA_DIR, UPLOAD_DIR, BACKUP_DIR):
    d.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{DATA_DIR / 'app.db'}")
# Render/Heroku style URLs
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

# Keep uploaded files in the database as well as on disk. Needed where the disk is not persistent
# (e.g. Render's free plan). Default: on whenever the database is not the local SQLite file.
STORE_FILES_IN_DB = os.environ.get("STORE_FILES_IN_DB", "auto").lower()
STORE_FILES_IN_DB = (not DATABASE_URL.startswith("sqlite")) if STORE_FILES_IN_DB == "auto" else STORE_FILES_IN_DB == "true"

_secret_file = DATA_DIR / ".secret_key"
if os.environ.get("SECRET_KEY"):
    SECRET_KEY = os.environ["SECRET_KEY"]
else:
    if not _secret_file.exists():
        _secret_file.write_text(secrets.token_urlsafe(48))
    SECRET_KEY = _secret_file.read_text().strip()

TOKEN_HOURS = int(os.environ.get("TOKEN_HOURS", "12"))
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "false").lower() == "true"

ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")
AI_ENABLED_ENV = os.environ.get("AI_ENABLED", "auto")   # auto | true | false
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "60"))

WEB_DIST = Path(os.environ.get("WEB_DIST", APP_DIR / "web" / "dist"))


def ai_available() -> bool:
    if AI_ENABLED_ENV == "false":
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
