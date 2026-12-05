"""Authentication (bcrypt passwords, signed JWT in an HttpOnly cookie) and role-based access."""
from __future__ import annotations

import datetime as dt
import time
from collections import defaultdict
from typing import Callable

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import SECRET_KEY, TOKEN_HOURS
from .db import User, get_db

COOKIE = "pcm_session"

# what each role may do
PERMISSIONS: dict[str, set[str]] = {
    "viewer": {"read", "export"},
    "estimator": {"read", "export", "upload", "edit_extraction", "insights", "programme"},
    "reviewer": {"read", "export", "upload", "edit_extraction", "insights", "programme", "approve"},
    "admin": {"read", "export", "upload", "edit_extraction", "insights", "programme", "approve", "admin",
              "override"},
}


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def make_token(user: User) -> str:
    exp = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=TOKEN_HOURS)
    return jwt.encode({"sub": str(user.id), "role": user.role, "exp": exp}, SECRET_KEY, algorithm="HS256")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    auth = request.headers.get("authorization", "")
    if not token and auth.lower().startswith("bearer "):
        token = auth[7:]
    if not token:
        raise HTTPException(401, "Not signed in")
    try:
        data = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired, sign in again") from None
    user = db.get(User, int(data["sub"]))
    if not user or not user.active:
        raise HTTPException(401, "Account disabled")
    return user


def can(user: User, perm: str) -> bool:
    return perm in PERMISSIONS.get(user.role, set())


def require(perm: str) -> Callable:
    def dep(user: User = Depends(current_user)) -> User:
        if not can(user, perm):
            raise HTTPException(403, f"Your role ({user.role}) cannot do this ({perm})")
        return user
    return dep


# simple in-memory login throttling
_fails: dict[str, list[float]] = defaultdict(list)


def throttle(key: str) -> None:
    now = time.time()
    _fails[key] = [t for t in _fails[key] if now - t < 900]
    if len(_fails[key]) >= 8:
        raise HTTPException(429, "Too many failed sign-ins. Try again in 15 minutes.")


def record_fail(key: str) -> None:
    _fails[key].append(time.time())
