"""Inbound identity-provider webhooks: verify, deduplicate, apply, audit."""
import json

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models
from app.audit import log
from app.config import settings
from app.signing import SignatureError, verify

ACTOR = "webhook:idp"


def _apply(db: Session, event_type: str, data: dict) -> str:
    email = str(data.get("email", "")).strip().lower()
    customer = db.scalars(select(models.Customer)
                          .where(models.Customer.email == email)).first()
    if not customer:
        return "ignored_unknown_customer"

    if event_type == "user.locked":
        customer.account_status = "locked"
        customer.lock_reason = data.get("reason", "too_many_failed_logins")
        customer.failed_login_count = int(data.get("failed_login_count",
                                                   customer.failed_login_count))
        return "customer_locked"
    if event_type == "user.suspended":
        customer.account_status = "suspended"
        customer.lock_reason = data.get("reason", "billing_fraud")
        return "customer_suspended"
    if event_type == "user.unlocked":
        # Confirmation of an unlock we requested, or one done directly in the provider.
        customer.account_status = "active"
        customer.lock_reason = None
        customer.failed_login_count = 0
        return "customer_unlocked"
    return "ignored_unknown_event"


def handle(db: Session, body: bytes, signature: str) -> dict:
    try:
        verify(settings.idp_webhook_secret, body, signature)
    except SignatureError as e:
        log(db, ACTOR, "webhook_rejected", "webhook", None, {"reason": str(e)})
        raise HTTPException(401, f"Invalid webhook signature: {e}")

    try:
        event = json.loads(body)
        event_id, event_type, data = str(event["id"]), str(event["type"]), dict(event["data"])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(400, "Webhook body must be JSON with id, type and data")
    if not 0 < len(event_id) <= 100 or len(event_type) > 100:  # WebhookEvent column sizes
        raise HTTPException(400, "Webhook id and type must be at most 100 characters")

    outcome = _apply(db, event_type, data)
    db.add(models.WebhookEvent(event_id=event_id, type=event_type, payload=event,
                               outcome=outcome))
    try:
        db.commit()  # event record and customer change commit together
    except IntegrityError:
        db.rollback()  # already processed: providers redeliver, so this is expected
        return {"event_id": event_id, "duplicate": True}

    log(db, ACTOR, "webhook_received", "webhook", None,
        {"event_id": event_id, "type": event_type, "email": data.get("email"),
         "outcome": outcome})
    return {"event_id": event_id, "duplicate": False, "outcome": outcome}
