from sqlalchemy import select

from app import models

SUP = {"X-User": "james"}
AGENT = {"X-User": "maria"}


def make_case(Session, action="unlock_account"):
    with Session() as db:
        c = models.Customer(email="a@x.com", name="A", account_status="locked",
                            lock_reason="too_many_failed_logins", failed_login_count=6)
        db.add(c)
        db.flush()
        t = models.Ticket(customer_id=c.id, sender_email="a@x.com", subject="s",
                          body="b", status="awaiting_approval")
        db.add(t)
        db.flush()
        inv = models.Investigation(ticket_id=t.id, report={}, confidence=0.9,
                                   recommended_action=action)
        db.add(inv)
        db.flush()
        ap = models.Approval(investigation_id=inv.id, ticket_id=t.id, action=action,
                             params={}, idempotency_key=f"inv-{inv.id}-{action}")
        db.add(ap)
        db.commit()
        return c.id, t.id, ap.id


def count_events(Session, event):
    with Session() as db:
        return len(db.scalars(select(models.AuditLog)
                              .where(models.AuditLog.event == event)).all())


def test_supervisor_approval_unlocks_account(env):
    client, Session = env
    cid, tid, aid = make_case(Session)
    r = client.post(f"/api/approvals/{aid}/approve", headers=SUP)
    assert r.status_code == 200 and r.json()["status"] == "executed"
    with Session() as db:
        c = db.get(models.Customer, cid)
        assert c.account_status == "active" and c.lock_reason is None
        t = db.get(models.Ticket, tid)
        assert t.status == "resolved" and t.resolution.startswith("unlocked")


def test_double_approve_executes_once(env):
    client, Session = env
    _, _, aid = make_case(Session)
    r1 = client.post(f"/api/approvals/{aid}/approve", headers=SUP)
    r2 = client.post(f"/api/approvals/{aid}/approve", headers=SUP)
    assert r1.json()["replayed"] is False
    assert r2.json()["replayed"] is True and r2.json()["status"] == "executed"
    assert count_events(Session, "action_executed") == 1


def test_agent_cannot_approve_unlock(env):
    client, Session = env
    cid, _, aid = make_case(Session)
    r = client.post(f"/api/approvals/{aid}/approve", headers=AGENT)
    assert r.status_code == 403
    with Session() as db:
        assert db.get(models.Approval, aid).status == "pending"
        assert db.get(models.Customer, cid).account_status == "locked"
    assert count_events(Session, "permission_denied") == 1


def test_state_change_blocks_execution(env):
    client, Session = env
    cid, tid, aid = make_case(Session)
    with Session() as db:  # customer gets suspended after the AI proposed the unlock
        c = db.get(models.Customer, cid)
        c.account_status = "suspended"
        c.lock_reason = "billing_fraud"
        db.commit()
    r = client.post(f"/api/approvals/{aid}/approve", headers=SUP)
    assert r.json()["status"] == "failed"
    with Session() as db:
        assert db.get(models.Customer, cid).account_status == "suspended"
        assert db.get(models.Ticket, tid).status == "escalated"
    assert count_events(Session, "action_failed") == 1


def test_reject_then_approve_conflicts(env):
    client, Session = env
    _, tid, aid = make_case(Session)
    r = client.post(f"/api/approvals/{aid}/reject", headers=AGENT,
                    json={"reason": "wrong customer"})
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    r2 = client.post(f"/api/approvals/{aid}/approve", headers=SUP)
    assert r2.status_code == 409
    with Session() as db:
        assert db.get(models.Ticket, tid).status == "open"


def test_overlong_reject_reason_is_422_not_a_db_error(env):
    client, Session = env
    _, _, aid = make_case(Session)
    r = client.post(f"/api/approvals/{aid}/reject", headers=AGENT, json={"reason": "x" * 501})
    assert r.status_code == 422
    with Session() as db:
        assert db.get(models.Approval, aid).status == "pending"


def test_unknown_user_is_unauthorized(env):
    client, Session = env
    _, _, aid = make_case(Session)
    r = client.post(f"/api/approvals/{aid}/approve", headers={"X-User": "mallory"})
    assert r.status_code == 401


def test_ticket_detail_includes_investigation_and_approval(env):
    client, Session = env
    _, tid, aid = make_case(Session)
    body = client.get(f"/api/tickets/{tid}", headers=AGENT).json()
    assert body["approval"]["id"] == aid
    assert body["investigation"]["recommended_action"] == "unlock_account"
