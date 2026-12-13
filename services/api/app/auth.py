import time
from collections import defaultdict, deque

import jwt
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.db import get_db

bearer = HTTPBearer(auto_error=False)  # also gives /docs an Authorize button

DEV_USERS = {"maria": "agent", "james": "supervisor"}  # dev mode only

ACTION_ROLES = {
    "unlock_account": {"supervisor"},
    "escalate_to_human": {"agent", "supervisor"},
    "reply_with_guidance": {"agent", "supervisor"},
}


def can_approve(role: str, action: str) -> bool:
    return role in ACTION_ROLES.get(action, set())


def check_config() -> None:
    if settings.auth_mode == "dev" and settings.app_env == "production":
        raise RuntimeError("AUTH_MODE=dev is not allowed when APP_ENV=production")
    if settings.auth_mode == "jwt" and len(settings.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET must be set to at least 32 characters")


def make_token(user: models.User) -> str:
    now = int(time.time())
    # The role is deliberately NOT in the token. It is read from the database per request.
    return jwt.encode({"sub": user.username, "iat": now,
                       "exp": now + settings.jwt_ttl_minutes * 60},
                      settings.jwt_secret, algorithm="HS256")


# --- login throttling (in-memory, per process) ---
MAX_FAILS, WINDOW = 5, 300
_fails: dict[str, deque] = defaultdict(deque)


def _prune(name: str) -> deque:
    q = _fails[name]
    cutoff = time.time() - WINDOW
    while q and q[0] < cutoff:
        q.popleft()
    return q


def too_many_failures(name: str) -> bool:
    return len(_prune(name)) >= MAX_FAILS


def record_failure(name: str) -> None:
    _prune(name).append(time.time())


def clear_failures(name: str) -> None:
    _fails.pop(name, None)


def _unauth(msg: str) -> HTTPException:
    return HTTPException(401, msg, headers={"WWW-Authenticate": "Bearer"})


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                 x_user: str = Header(default=""),
                 db: Session = Depends(get_db)) -> dict:
    if settings.auth_mode == "dev":
        name = x_user.strip().lower()
        role = DEV_USERS.get(name)
        if not role:
            raise HTTPException(401, "Unknown user. Send an X-User header (maria or james).")
        return {"name": name, "role": role}

    if creds is None:
        raise _unauth("Missing bearer token")
    try:
        claims = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=["HS256"],
                            options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        raise _unauth("Invalid or expired token")
    user = db.scalar(select(models.User).where(models.User.username == claims["sub"]))
    if not user or not user.active:
        raise _unauth("Unknown or disabled user")
    return {"name": user.username, "role": user.role}
