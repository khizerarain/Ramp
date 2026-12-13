from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import actions, models
from app.audit import log
from app.auth import can_approve


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_for_investigation(db: Session, ticket: models.Ticket,
                             inv: models.Investigation) -> models.Approval:
    # A re-investigation supersedes any older pending request for the same ticket.
    for old in db.scalars(select(models.Approval).where(
            models.Approval.ticket_id == ticket.id,
            models.Approval.status == "pending")).all():
        old.status = "superseded"
    ap = models.Approval(
        investigation_id=inv.id, ticket_id=ticket.id, action=inv.recommended_action,
        params={"customer_id": ticket.customer_id},
        idempotency_key=f"inv-{inv.id}-{inv.recommended_action}",
    )
    db.add(ap)
    db.commit()
    db.refresh(ap)
    log(db, "system", "approval_requested", "approval", ap.id,
        {"ticket_id": ticket.id, "action": ap.action})
    return ap


def _claim(db: Session, approval_id: int, new_status: str, user: dict,
           from_status: str = "pending") -> bool:
    res = db.execute(
        update(models.Approval)
        .where(models.Approval.id == approval_id, models.Approval.status == from_status)
        .values(status=new_status, decided_by=user["name"], decided_at=_now())
    )
    db.commit()
    return res.rowcount == 1


def _execute(db: Session, approval_id: int, user: dict) -> models.Approval:
    ap = db.get(models.Approval, approval_id)
    try:
        result = actions.execute(db, ap, user["name"])
        ap.status = "executed"
        ap.result = result
        ap.executed_at = _now()
        db.commit()  # action effects and approval status commit together
        log(db, "system", "action_executed", "approval", ap.id,
            {"action": ap.action, "result": result})
    except Exception as e:
        db.rollback()
        ap = db.get(models.Approval, approval_id)
        ap.status = "failed"
        ap.result = {"error": str(e)}
        db.get(models.Ticket, ap.ticket_id).status = "escalated"
        db.commit()
        log(db, "system", "action_failed", "approval", ap.id,
            {"action": ap.action, "error": str(e)})
    return ap


def approve(db: Session, approval_id: int, user: dict) -> tuple[models.Approval, bool]:
    ap = db.get(models.Approval, approval_id)
    if not ap:
        raise HTTPException(404, "Approval not found")
    if not can_approve(user["role"], ap.action):
        log(db, f"user:{user['name']}", "permission_denied", "approval", ap.id,
            {"action": ap.action, "role": user["role"]})
        raise HTTPException(403, f"Role '{user['role']}' cannot approve '{ap.action}'")

    # Idempotent replay: already decided, so return the stored outcome.
    if ap.status in ("approved", "executed", "failed"):
        return ap, True
    if not _claim(db, ap.id, "approved", user):
        db.refresh(ap)
        if ap.status in ("approved", "executed", "failed"):
            return ap, True
        raise HTTPException(409, f"Approval is already {ap.status}")

    db.refresh(ap)
    log(db, f"user:{user['name']}", "approval_approved", "approval", ap.id,
        {"action": ap.action})
    return _execute(db, ap.id, user), False


def retry(db: Session, approval_id: int, user: dict) -> models.Approval:
    ap = db.get(models.Approval, approval_id)
    if not ap:
        raise HTTPException(404, "Approval not found")
    if not can_approve(user["role"], ap.action):
        log(db, f"user:{user['name']}", "permission_denied", "approval", ap.id,
            {"action": ap.action, "role": user["role"]})
        raise HTTPException(403, f"Role '{user['role']}' cannot retry '{ap.action}'")
    if ap.status != "failed":
        raise HTTPException(409, f"Only failed approvals can be retried (status is {ap.status})")
    ticket = db.get(models.Ticket, ap.ticket_id)
    if ticket.status != "escalated":
        raise HTTPException(409, f"Ticket is now '{ticket.status}'; it changed since the failure")
    if not _claim(db, ap.id, "approved", user, from_status="failed"):
        db.refresh(ap)
        raise HTTPException(409, f"Approval is already {ap.status}")
    db.refresh(ap)
    log(db, f"user:{user['name']}", "approval_retried", "approval", ap.id, {"action": ap.action})
    return _execute(db, ap.id, user)


def reject(db: Session, approval_id: int, user: dict, reason: str) -> models.Approval:
    ap = db.get(models.Approval, approval_id)
    if not ap:
        raise HTTPException(404, "Approval not found")
    if not _claim(db, ap.id, "rejected", user):
        db.refresh(ap)
        raise HTTPException(409, f"Approval is already {ap.status}")
    db.refresh(ap)
    ap.reject_reason = reason
    db.get(models.Ticket, ap.ticket_id).status = "open"
    db.commit()
    log(db, f"user:{user['name']}", "approval_rejected", "approval", ap.id,
        {"action": ap.action, "reason": reason})
    return ap
