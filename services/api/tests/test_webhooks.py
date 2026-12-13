import json
import time

from sqlalchemy import select

from app import models
from app.config import settings
from app.signing import SIGNATURE_HEADER, sign
from tests.test_approvals import SUP, count_events, make_case


def post_event(client, event, secret=None, timestamp=None):
    body = json.dumps(event).encode()
    sig = sign(secret or settings.idp_webhook_secret, body, timestamp)
    return client.post("/api/webhooks/idp", content=body,
                       headers={"Content-Type": "application/json", SIGNATURE_HEADER: sig})


def event(type_, email="a@x.com", id_="evt_1", **data):
    return {"id": id_, "type": type_, "data": {"email": email, **data}}


def test_signed_lock_event_updates_customer(env):
    client, Session = env
    cid, _, _ = make_case(Session)
    with Session() as db:
        db.get(models.Customer, cid).account_status = "active"
        db.commit()
    r = post_event(client, event("user.locked", failed_login_count=7))
    assert r.status_code == 200 and r.json()["outcome"] == "customer_locked"
    with Session() as db:
        c = db.get(models.Customer, cid)
        assert c.account_status == "locked" and c.failed_login_count == 7
    assert count_events(Session, "webhook_received") == 1


def test_bad_signature_is_rejected(env):
    client, Session = env
    cid, _, _ = make_case(Session)
    r = post_event(client, event("user.suspended"), secret="wrong-secret")
    assert r.status_code == 401
    with Session() as db:
        assert db.get(models.Customer, cid).account_status == "locked"
    assert count_events(Session, "webhook_rejected") == 1


def test_stale_timestamp_is_rejected_as_replay(env):
    client, Session = env
    make_case(Session)
    r = post_event(client, event("user.suspended"), timestamp=int(time.time()) - 3600)
    assert r.status_code == 401 and "replay" in r.json()["detail"]


def test_redelivered_event_is_processed_once(env):
    client, Session = env
    make_case(Session)
    first = post_event(client, event("user.locked"))
    second = post_event(client, event("user.locked"))
    assert first.json()["duplicate"] is False and second.json()["duplicate"] is True
    with Session() as db:
        assert len(db.scalars(select(models.WebhookEvent)).all()) == 1
    assert count_events(Session, "webhook_received") == 1


def test_overlong_event_id_is_400_not_a_db_error(env):
    client, Session = env
    make_case(Session)
    r = post_event(client, event("user.locked", id_="e" * 101))
    assert r.status_code == 400
    with Session() as db:
        assert db.scalars(select(models.WebhookEvent)).all() == []


def test_unknown_customer_is_acknowledged_but_ignored(env):
    client, _ = env
    r = post_event(client, event("user.locked", email="nobody@x.com"))
    assert r.status_code == 200 and r.json()["outcome"] == "ignored_unknown_customer"


def test_suspension_webhook_blocks_pending_unlock(env):
    client, Session = env
    cid, tid, aid = make_case(Session)  # AI proposed an unlock; approval is pending
    post_event(client, event("user.suspended", reason="billing_fraud"))
    r = client.post(f"/api/approvals/{aid}/approve", headers=SUP)
    assert r.json()["status"] == "failed"
    with Session() as db:
        assert db.get(models.Customer, cid).account_status == "suspended"
        assert db.get(models.Ticket, tid).status == "escalated"
