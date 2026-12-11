from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models, policy


class ActionBlocked(Exception):
    pass


def _idp_unlock(email: str, idempotency_key: str) -> dict:
    """Stand-in for the customer's identity-provider API.
    Phase 6 replaces this with a real adapter that sends the idempotency key."""
    return {"provider": "mock-idp", "email": email, "unlocked": True, "key": idempotency_key}


def _unlock_account(db: Session, ticket, customer, approval, actor: str) -> dict:
    history = db.scalars(
        select(models.Ticket).where(models.Ticket.customer_id == customer.id,
                                    models.Ticket.id != ticket.id)
    ).all()
    _, blockers = policy.enforce(
        {"recommended_action": "unlock_account", "confidence": 1.0},
        ticket, customer, history,
    )
    if blockers:
        raise ActionBlocked("; ".join(blockers))

    api = _idp_unlock(customer.email, approval.idempotency_key)
    customer.account_status = "active"
    customer.lock_reason = None
    customer.failed_login_count = 0
    ticket.status = "resolved"
    # Must start with "unlocked": policy.py counts prior unlocks by this prefix.
    ticket.resolution = f"unlocked by support (approved by {actor})"
    return {"idp": api}


def _escalate(db, ticket, customer, approval, actor) -> dict:
    ticket.status = "escalated"
    ticket.resolution = "escalated to human"
    return {"escalated": True}


def _reply(db, ticket, customer, approval, actor) -> dict:
    ticket.status = "resolved"
    ticket.resolution = "replied with guidance"
    return {"replied": True}  # sending the real email is a Phase 6 integration


EXECUTORS = {
    "unlock_account": _unlock_account,
    "escalate_to_human": _escalate,
    "reply_with_guidance": _reply,
}


def execute(db: Session, approval: models.Approval, actor: str) -> dict:
    fn = EXECUTORS.get(approval.action)
    if not fn:
        raise ActionBlocked(f"No executor for action '{approval.action}'")
    ticket = db.get(models.Ticket, approval.ticket_id)
    customer = db.get(models.Customer, ticket.customer_id)
    return fn(db, ticket, customer, approval, actor)
