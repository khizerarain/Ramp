"""Simulated external identity provider, so the HTTP adapter and webhooks run over a real
network boundary in local demos. Run: uvicorn idp_sim.main:app --port 8100

State is in memory and resets on restart; use sync_idp.py to load Ramp's customers."""
import json
import threading
import time
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException
from pydantic import BaseModel

from app.config import settings
from app.signing import SIGNATURE_HEADER, sign

app = FastAPI(title="Simulated Identity Provider",
              description="Stand-in for an external IdP (Okta/Auth0-style) used by Ramp demos.")

_lock = threading.Lock()
USERS: dict[str, dict] = {}
IDEMPOTENCY: dict[str, dict] = {}
REQUESTS: list[dict] = []
DELIVERIES: list[dict] = []
FAULTS = {"fail_next": 0}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_token(authorization: str) -> None:
    if authorization != f"Bearer {settings.idp_api_token}":
        raise HTTPException(401, "invalid API token")


def deliver(event_type: str, data: dict) -> None:
    """Send a signed webhook to Ramp, retrying on 5xx and network errors."""
    event = {"id": f"evt_{uuid.uuid4().hex[:16]}", "type": event_type,
             "created": int(time.time()), "data": data}
    body = json.dumps(event).encode()
    status: int | str = "unsent"
    for attempt in range(1, 4):
        try:
            r = httpx.post(settings.ramp_webhook_url, content=body, timeout=5, headers={
                "Content-Type": "application/json",
                SIGNATURE_HEADER: sign(settings.idp_webhook_secret, body)})
            status = r.status_code
            if r.status_code < 500:
                break
        except httpx.TransportError as e:
            status = type(e).__name__
        time.sleep(attempt)
    with _lock:
        DELIVERIES.append({"at": _now(), "event_id": event["id"], "type": event_type,
                           "email": data.get("email"), "ramp_status": status})


@app.post("/v1/users/{email}/unlock")
def unlock(email: str, background: BackgroundTasks, authorization: str = Header(default=""),
           idempotency_key: str = Header(default="")):
    _require_token(authorization)
    if not idempotency_key:
        raise HTTPException(400, "Idempotency-Key header is required")
    email = email.lower()
    with _lock:
        entry = {"at": _now(), "email": email, "idempotency_key": idempotency_key}
        REQUESTS.append(entry)
        if FAULTS["fail_next"] > 0:
            FAULTS["fail_next"] -= 1
            entry["outcome"] = "503 injected fault"
            raise HTTPException(503, "injected fault: provider temporarily unavailable")
        if idempotency_key in IDEMPOTENCY:
            entry["outcome"] = "replayed"
            return {**IDEMPOTENCY[idempotency_key], "replayed": True}
        user = USERS.get(email)
        if not user:
            entry["outcome"] = "404 unknown user"
            raise HTTPException(404, f"no user {email}")
        if user["status"] == "suspended":
            entry["outcome"] = "409 suspended"
            raise HTTPException(409, "user is suspended; unlock is not permitted")
        user.update(status="active", reason=None, failed_login_count=0)
        response = {"email": email, "status": "active", "request_id": f"req_{uuid.uuid4().hex[:12]}"}
        IDEMPOTENCY[idempotency_key] = response
        entry["outcome"] = "unlocked"
    background.add_task(deliver, "user.unlocked", {"email": email})
    return {**response, "replayed": False}


class UserIn(BaseModel):
    status: str = "active"
    reason: str | None = None
    failed_login_count: int = 0


class FaultsIn(BaseModel):
    fail_next: int = 0


@app.put("/admin/users/{email}")
def upsert_user(email: str, body: UserIn):
    with _lock:
        USERS[email.lower()] = body.model_dump()
    return {"email": email.lower(), **USERS[email.lower()]}


def _change(email: str, background: BackgroundTasks, event_type: str, **fields) -> dict:
    email = email.lower()
    with _lock:
        user = USERS.setdefault(email, UserIn().model_dump())
        user.update(fields)
    background.add_task(deliver, event_type, {"email": email, **fields})
    return {"email": email, **user}


@app.post("/admin/users/{email}/lock")
def lock_user(email: str, background: BackgroundTasks, failed_login_count: int = 5,
              reason: str = "too_many_failed_logins"):
    return _change(email, background, "user.locked", status="locked", reason=reason,
                   failed_login_count=failed_login_count)


@app.post("/admin/users/{email}/suspend")
def suspend_user(email: str, background: BackgroundTasks, reason: str = "billing_fraud"):
    return _change(email, background, "user.suspended", status="suspended", reason=reason)


@app.post("/admin/faults")
def set_faults(body: FaultsIn):
    with _lock:
        FAULTS["fail_next"] = body.fail_next
    return FAULTS


@app.get("/admin/state")
def state():
    with _lock:
        return {"users": USERS, "faults": FAULTS,
                "requests": REQUESTS[-50:], "webhook_deliveries": DELIVERIES[-50:]}


@app.post("/admin/reset")
def reset():
    with _lock:
        for store in (USERS, IDEMPOTENCY):
            store.clear()
        REQUESTS.clear()
        DELIVERIES.clear()
        FAULTS["fail_next"] = 0
    return {"reset": True}
