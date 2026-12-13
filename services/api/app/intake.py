"""Signed ticket intake from the customer's support platform (POST /webhooks/tickets)."""
import hashlib
import hmac
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models
from app.audit import log
from app.config import settings
from app.db import get_db

router = APIRouter()
MAX_SKEW_SECONDS = 300
MAX_BODY_BYTES = 64_000


class TicketPayload(BaseModel):
    external_id: str = Field(min_length=1, max_length=100)
    # Which account the ticket is about vs who sent it. Kept separate so the
    # sender-matches-account policy check still sees a mismatch.
    account_email: str = Field(min_length=3, max_length=255)
    sender_email: str = Field(min_length=3, max_length=255)
    subject: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1, max_length=10_000)


def verify(raw: bytes, timestamp: str, signature: str) -> None:
    secret = settings.webhook_secret
    if not secret:  # fail closed: no secret configured means no intake
        raise HTTPException(503, "Webhook intake is not configured")
    try:
        age = abs(time.time() - int(timestamp))
    except ValueError:
        raise HTTPException(401, "Invalid signature")
    expected = "sha256=" + hmac.new(
        secret.encode(), timestamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
    # One generic error for every failure, so callers learn nothing about which check failed.
    if age > MAX_SKEW_SECONDS or not hmac.compare_digest(expected.encode(), signature.encode()):
        raise HTTPException(401, "Invalid signature")


def _existing(db: Session, external_id: str):
    return db.scalar(select(models.Ticket).where(models.Ticket.external_id == external_id))


@router.post("/webhooks/tickets")
async def ticket_webhook(request: Request, response: Response,
                         db: Session = Depends(get_db)):
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        raise HTTPException(413, "Payload too large")
    verify(raw, request.headers.get("x-timestamp", ""), request.headers.get("x-signature", ""))

    try:
        p = TicketPayload.model_validate_json(raw)
    except ValidationError as e:
        raise HTTPException(422, [{"loc": x["loc"], "msg": x["msg"]} for x in e.errors()])

    if (dup := _existing(db, p.external_id)):
        return {"status": "duplicate", "ticket_id": dup.id}

    customer = db.scalar(select(models.Customer).where(
        func.lower(models.Customer.email) == p.account_email.strip().lower()))
    if not customer:
        # Acknowledge with 2xx. A 4xx or 5xx makes the sender retry forever.
        log(db, "webhook:support-platform", "ticket_unmatched", "ticket", None,
            {"external_id": p.external_id})
        response.status_code = 202
        return {"status": "unmatched"}

    ticket = models.Ticket(
        customer_id=customer.id, sender_email=p.sender_email.strip(),
        subject=p.subject, body=p.body, external_id=p.external_id, source="webhook")
    db.add(ticket)
    try:
        db.commit()
    except IntegrityError:  # two deliveries raced; the unique constraint caught it
        db.rollback()
        dup = _existing(db, p.external_id)
        return {"status": "duplicate", "ticket_id": dup.id if dup else None}

    db.refresh(ticket)
    log(db, "webhook:support-platform", "ticket_received", "ticket", ticket.id,
        {"external_id": p.external_id})
    response.status_code = 201
    return {"status": "created", "ticket_id": ticket.id}
