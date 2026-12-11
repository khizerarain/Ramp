from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import agent, models
from app.config import settings
from app.db import Base, engine, get_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(
    title=settings.app_name,
    description="Enterprise Operations Intelligence Platform",
    version=settings.version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "healthy", "service": "ramp-api", "version": settings.version}


@app.get("/api/tickets")
def list_tickets(db: Session = Depends(get_db)):
    tickets = db.scalars(select(models.Ticket).order_by(models.Ticket.id.desc())).all()
    return [
        {"id": t.id, "subject": t.subject, "status": t.status, "customer_id": t.customer_id}
        for t in tickets
    ]


@app.get("/api/tickets/{ticket_id}")
def get_ticket(ticket_id: int, db: Session = Depends(get_db)):
    t = db.get(models.Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "Ticket not found")
    c = db.get(models.Customer, t.customer_id)
    return {"id": t.id, "subject": t.subject, "body": t.body, "status": t.status,
            "category": t.category, "sender_email": t.sender_email,
            "customer": {"id": c.id, "name": c.name, "email": c.email,
                         "account_status": c.account_status}}


@app.post("/api/tickets/{ticket_id}/investigate")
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


@app.get("/api/audit")
def audit(db: Session = Depends(get_db)):
    rows = db.scalars(select(models.AuditLog).order_by(models.AuditLog.id.desc()).limit(100)).all()
    return [{"id": a.id, "actor": a.actor, "event": a.event, "entity": a.entity,
             "entity_id": a.entity_id, "details": a.details, "at": a.created_at} for a in rows]
