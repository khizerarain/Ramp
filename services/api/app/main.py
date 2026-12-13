from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import agent, approvals, auth, intake, models, webhooks
from app.audit import log
from app.auth import current_user
from app.config import settings
from app.db import Base, engine, get_db
from app.security import DUMMY_HASH, verify_password


@asynccontextmanager
async def lifespan(app: FastAPI):
    auth.check_config()
    if settings.app_env == "dev":
        Base.metadata.create_all(engine)  # demo and production use Alembic migrations
    yield


prod = settings.app_env == "production"
app = FastAPI(
    title=settings.app_name,
    description="Enterprise Operations Intelligence Platform",
    version=settings.version,
    lifespan=lifespan,
    docs_url=None if prod else "/docs",
    redoc_url=None if prod else "/redoc",
    openapi_url=None if prod else "/openapi.json",
)
app.include_router(intake.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "healthy", "service": "ramp-api", "version": settings.version,
            "idp_provider": settings.idp_provider}


@app.post("/api/webhooks/idp")
async def idp_webhook(request: Request, x_idp_signature: str = Header(default=""),
                      db: Session = Depends(get_db)):
    return webhooks.handle(db, await request.body(), x_idp_signature)


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


@app.post("/api/auth/login")
def login(body: LoginBody, db: Session = Depends(get_db)):
    if settings.auth_mode != "jwt":
        raise HTTPException(404, "Login is disabled in dev auth mode")
    name = body.username.strip().lower()
    if auth.too_many_failures(name):
        log(db, "system", "login_throttled", "user", None, {"username": name})
        raise HTTPException(429, "Too many failed attempts. Try again in a few minutes.")
    user = db.scalar(select(models.User).where(models.User.username == name))
    ok = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if not (user and user.active and ok):
        auth.record_failure(name)
        log(db, "system", "login_failed", "user", None, {"username": name})
        raise HTTPException(401, "Invalid username or password")
    auth.clear_failures(name)
    log(db, f"user:{user.username}", "login_succeeded", "user", user.id)
    return {"access_token": auth.make_token(user), "token_type": "bearer",
            "name": user.username, "role": user.role}


@app.get("/api/tickets", dependencies=[Depends(current_user)])
def list_tickets(db: Session = Depends(get_db)):
    rows = db.execute(
        select(models.Ticket, models.Customer)
        .join(models.Customer, models.Customer.id == models.Ticket.customer_id)
        .order_by(models.Ticket.id.desc())
    ).all()
    return [{"id": t.id, "subject": t.subject, "status": t.status,
             "category": t.category, "sender_email": t.sender_email,
             "customer_id": c.id, "customer_name": c.name,
             "created_at": t.created_at} for t, c in rows]


@app.get("/api/tickets/{ticket_id}", dependencies=[Depends(current_user)])
def get_ticket(ticket_id: int, db: Session = Depends(get_db)):
    t = db.get(models.Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "Ticket not found")
    c = db.get(models.Customer, t.customer_id)
    inv = db.scalars(select(models.Investigation)
                     .where(models.Investigation.ticket_id == t.id)
                     .order_by(models.Investigation.id.desc())).first()
    ap = db.scalars(select(models.Approval)
                    .where(models.Approval.ticket_id == t.id)
                    .order_by(models.Approval.id.desc())).first()
    return {
        "id": t.id, "subject": t.subject, "body": t.body, "status": t.status,
        "category": t.category, "sender_email": t.sender_email,
        "customer": {"id": c.id, "name": c.name, "email": c.email,
                     "account_status": c.account_status, "lock_reason": c.lock_reason},
        "investigation": None if not inv else {
            "id": inv.id, "confidence": inv.confidence,
            "recommended_action": inv.recommended_action,
            "report": inv.report, "created_at": inv.created_at},
        "approval": approval_view(db, ap) if ap else None,
    }


@app.post("/api/tickets/{ticket_id}/investigate", dependencies=[Depends(current_user)])
def investigate(ticket_id: int, db: Session = Depends(get_db)):
    t = db.get(models.Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "Ticket not found")
    try:
        inv = agent.run_investigation(db, t)
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return {"investigation_id": inv.id, "confidence": inv.confidence,
            "recommended_action": inv.recommended_action, "report": inv.report}


@app.get("/api/audit", dependencies=[Depends(current_user)])
def audit(db: Session = Depends(get_db)):
    rows = db.scalars(select(models.AuditLog).order_by(models.AuditLog.id.desc()).limit(100)).all()
    return [{"id": a.id, "actor": a.actor, "event": a.event, "entity": a.entity,
             "entity_id": a.entity_id, "details": a.details, "at": a.created_at} for a in rows]


class RejectBody(BaseModel):
    reason: str = Field(default="", max_length=500)  # Approval.reject_reason is String(500)


def approval_view(db: Session, a: models.Approval) -> dict:
    inv = db.get(models.Investigation, a.investigation_id)
    t = db.get(models.Ticket, a.ticket_id)
    rep = inv.report or {}
    return {"id": a.id, "status": a.status, "action": a.action,
            "ticket_id": a.ticket_id, "ticket_subject": t.subject,
            "confidence": inv.confidence, "summary": rep.get("summary"),
            "ai_proposed_action": rep.get("ai_proposed_action"),
            "policy_overrides": rep.get("policy_overrides", []),
            "decided_by": a.decided_by, "result": a.result,
            "reject_reason": a.reject_reason}


@app.get("/api/approvals", dependencies=[Depends(current_user)])
def list_approvals(status: str | None = None, db: Session = Depends(get_db)):
    q = select(models.Approval).order_by(models.Approval.id.desc())
    if status:
        q = q.where(models.Approval.status == status)
    return [approval_view(db, a) for a in db.scalars(q).all()]


@app.post("/api/approvals/{approval_id}/approve")
def approve_approval(approval_id: int, user: dict = Depends(current_user),
                     db: Session = Depends(get_db)):
    ap, replayed = approvals.approve(db, approval_id, user)
    return {**approval_view(db, ap), "replayed": replayed}


@app.post("/api/approvals/{approval_id}/reject")
def reject_approval(approval_id: int, body: RejectBody,
                    user: dict = Depends(current_user), db: Session = Depends(get_db)):
    ap = approvals.reject(db, approval_id, user, body.reason)
    return approval_view(db, ap)


@app.post("/api/approvals/{approval_id}/retry")
def retry_approval(approval_id: int, user: dict = Depends(current_user),
                   db: Session = Depends(get_db)):
    ap = approvals.retry(db, approval_id, user)
    return approval_view(db, ap)
