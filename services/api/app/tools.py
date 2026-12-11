import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models


def get_customer(db: Session, ticket: models.Ticket) -> dict:
    c = db.get(models.Customer, ticket.customer_id)
    return {
        "customer_id": c.id, "name": c.name, "email": c.email, "plan": c.plan,
        "account_status": c.account_status, "lock_reason": c.lock_reason,
        "failed_login_count": c.failed_login_count,
    }


def get_ticket_history(db: Session, ticket: models.Ticket) -> list[dict]:
    rows = db.scalars(
        select(models.Ticket)
        .where(models.Ticket.customer_id == ticket.customer_id,
               models.Ticket.id != ticket.id)
        .order_by(models.Ticket.id.desc())
        .limit(10)
    ).all()
    return [{"ticket_id": t.id, "subject": t.subject, "status": t.status,
             "resolution": t.resolution} for t in rows]


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9_]{3,}", text.lower()))


def search_docs(db: Session, ticket: models.Ticket, query: str) -> list[dict]:
    q = _words(query)
    scored = []
    for d in db.scalars(select(models.Document)).all():
        score = 3 * len(q & _words(d.title)) + len(q & _words(d.content))
        if score:
            scored.append((score, d))
    scored.sort(key=lambda x: -x[0])
    return [{"doc_id": d.id, "title": d.title, "content": d.content}
            for _, d in scored[:3]]


def dispatch(name: str, args: dict, db: Session, ticket: models.Ticket):
    if name == "get_customer":
        return get_customer(db, ticket)
    if name == "get_ticket_history":
        return get_ticket_history(db, ticket)
    if name == "search_docs":
        return search_docs(db, ticket, str(args.get("query", "")))
    return {"error": f"unknown tool {name}"}
