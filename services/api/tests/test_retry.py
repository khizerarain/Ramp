from app import actions, models
from tests.test_approvals import AGENT, SUP, count_events, make_case
from tests.test_idp import FakeIdP


def failed_case(client, Session, monkeypatch):
    cid, tid, aid = make_case(Session)
    fake = FakeIdP(fail=True)
    monkeypatch.setattr(actions, "get_idp", lambda: fake)
    assert client.post(f"/api/approvals/{aid}/approve", headers=SUP).json()["status"] == "failed"
    return cid, tid, aid, fake


def test_retry_after_outage_reuses_the_idempotency_key(env, monkeypatch):
    client, Session = env
    cid, tid, aid, fake = failed_case(client, Session, monkeypatch)
    fake.fail = False
    r = client.post(f"/api/approvals/{aid}/retry", headers=SUP)
    assert r.status_code == 200 and r.json()["status"] == "executed"
    assert len(fake.calls) == 2 and fake.calls[0][1] == fake.calls[1][1]
    with Session() as db:
        assert db.get(models.Customer, cid).account_status == "active"
        assert db.get(models.Ticket, tid).status == "resolved"
    assert count_events(Session, "approval_retried") == 1


def test_retry_only_applies_to_failed_approvals(env):
    client, Session = env
    _, _, aid = make_case(Session)
    assert client.post(f"/api/approvals/{aid}/retry", headers=SUP).status_code == 409


def test_retry_blocked_when_ticket_changed(env, monkeypatch):
    client, Session = env
    _, tid, aid, fake = failed_case(client, Session, monkeypatch)
    with Session() as db:  # a human resolved the ticket manually in the meantime
        db.get(models.Ticket, tid).status = "resolved"
        db.commit()
    fake.fail = False
    assert client.post(f"/api/approvals/{aid}/retry", headers=SUP).status_code == 409
    assert len(fake.calls) == 1


def test_agent_cannot_retry_unlock(env, monkeypatch):
    client, Session = env
    _, _, aid, _ = failed_case(client, Session, monkeypatch)
    assert client.post(f"/api/approvals/{aid}/retry", headers=AGENT).status_code == 403
    with Session() as db:
        assert db.get(models.Approval, aid).status == "failed"


def test_second_retry_conflicts(env, monkeypatch):
    client, Session = env
    _, _, aid, fake = failed_case(client, Session, monkeypatch)
    fake.fail = False
    client.post(f"/api/approvals/{aid}/retry", headers=SUP)
    assert client.post(f"/api/approvals/{aid}/retry", headers=SUP).status_code == 409
    assert len(fake.calls) == 2
