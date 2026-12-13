import hashlib
import hmac
import json
import time

import pytest
from sqlalchemy import select

from app import models
from app.config import settings
from tests.test_approvals import make_case

SECRET = "s3cret"
URL = "/webhooks/tickets"
PAYLOAD = {"external_id": "ZD-1", "account_email": "a@x.com", "sender_email": "a@x.com",
           "subject": "Locked out", "body": "Please help"}


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setattr(settings, "webhook_secret", SECRET)


def post(client, payload=PAYLOAD, secret=SECRET, ts=None):
    raw = json.dumps(payload).encode()
    stamp = str(ts if ts is not None else int(time.time()))
    sig = hmac.new(secret.encode(), stamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
    return client.post(URL, content=raw, headers={
        "Content-Type": "application/json",
        "X-Timestamp": stamp, "X-Signature": f"sha256={sig}"})


def webhook_tickets(Session):
    with Session() as db:
        rows = db.scalars(select(models.Ticket)
                          .where(models.Ticket.source == "webhook")).all()
        return [(t.external_id, t.sender_email,
                 db.get(models.Customer, t.customer_id).email) for t in rows]


def test_valid_webhook_creates_ticket(env):
    client, Session = env
    make_case(Session)
    r = post(client)
    assert r.status_code == 201 and r.json()["status"] == "created"
    assert webhook_tickets(Session) == [("ZD-1", "a@x.com", "a@x.com")]


def test_sender_mismatch_is_preserved(env):
    client, Session = env
    make_case(Session)
    post(client, {**PAYLOAD, "sender_email": "other@gmail.com"})
    assert webhook_tickets(Session) == [("ZD-1", "other@gmail.com", "a@x.com")]


def test_bad_signature_is_rejected(env):
    client, Session = env
    make_case(Session)
    assert post(client, secret="wrong").status_code == 401
    assert webhook_tickets(Session) == []


def test_stale_timestamp_is_rejected(env):
    client, Session = env
    make_case(Session)
    assert post(client, ts=int(time.time()) - 3600).status_code == 401
    assert webhook_tickets(Session) == []


def test_duplicate_delivery_creates_one_ticket(env):
    client, Session = env
    make_case(Session)
    post(client)
    r = post(client)
    assert r.status_code == 200 and r.json()["status"] == "duplicate"
    assert len(webhook_tickets(Session)) == 1


def test_unknown_account_is_acknowledged_but_not_created(env):
    client, Session = env
    make_case(Session)
    r = post(client, {**PAYLOAD, "account_email": "nobody@x.com"})
    assert r.status_code == 202 and r.json()["status"] == "unmatched"
    assert webhook_tickets(Session) == []
    with Session() as db:
        events = db.scalars(select(models.AuditLog)
                            .where(models.AuditLog.event == "ticket_unmatched")).all()
        assert len(events) == 1


def test_unconfigured_secret_fails_closed(env, monkeypatch):
    client, Session = env
    make_case(Session)
    monkeypatch.setattr(settings, "webhook_secret", "")
    assert post(client).status_code == 503
    assert webhook_tickets(Session) == []


def test_invalid_payload_is_422(env):
    client, Session = env
    make_case(Session)
    bad = {k: v for k, v in PAYLOAD.items() if k != "subject"}
    assert post(client, bad).status_code == 422
