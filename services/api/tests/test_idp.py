import httpx
import pytest
from fastapi.testclient import TestClient

from app import actions, models
from app.idp import HttpIdP, IdPError, IdPUnavailable
from idp_sim import main as sim
from tests.test_approvals import SUP, count_events, make_case


def adapter(handler, attempts=3):
    sleeps: list[float] = []
    idp = HttpIdP("http://idp.test", "tok", attempts=attempts,
                  client=httpx.Client(transport=httpx.MockTransport(handler)),
                  sleep=sleeps.append)
    return idp, sleeps


def test_sends_token_and_idempotency_key():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json={"status": "active", "replayed": False})

    idp, _ = adapter(handler)
    out = idp.unlock("a@x.com", "inv-1-unlock_account")
    assert out["status"] == "active" and out["attempts"] == 1
    assert seen[0].url.raw_path == b"/v1/users/a%40x.com/unlock"
    assert seen[0].headers["Authorization"] == "Bearer tok"
    assert seen[0].headers["Idempotency-Key"] == "inv-1-unlock_account"


def test_retries_transient_errors_with_the_same_key():
    keys = []

    def handler(req):
        keys.append(req.headers["Idempotency-Key"])
        return httpx.Response(503) if len(keys) < 3 else httpx.Response(200, json={})

    idp, sleeps = adapter(handler)
    assert idp.unlock("a@x.com", "k1")["attempts"] == 3
    assert keys == ["k1", "k1", "k1"] and len(sleeps) == 2


def test_client_errors_are_not_retried():
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(404, text="no user")

    idp, _ = adapter(handler)
    with pytest.raises(IdPError) as e:
        idp.unlock("a@x.com", "k1")
    assert not isinstance(e.value, IdPUnavailable) and len(calls) == 1


def test_gives_up_after_max_attempts():
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(503)

    idp, _ = adapter(handler)
    with pytest.raises(IdPUnavailable, match="3 attempts"):
        idp.unlock("a@x.com", "k1")
    assert len(calls) == 3


class FakeIdP:
    name = "fake"

    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def unlock(self, email, idempotency_key):
        self.calls.append((email, idempotency_key))
        if self.fail:
            raise IdPUnavailable("identity provider unavailable")
        return {"provider": self.name, "unlocked": True}


def test_unlock_passes_the_approvals_idempotency_key(env, monkeypatch):
    client, Session = env
    _, _, aid = make_case(Session)
    fake = FakeIdP()
    monkeypatch.setattr(actions, "get_idp", lambda: fake)
    r = client.post(f"/api/approvals/{aid}/approve", headers=SUP)
    assert r.json()["status"] == "executed"
    with Session() as db:
        key = db.get(models.Approval, aid).idempotency_key
    assert fake.calls == [("a@x.com", key)]


def test_double_approval_calls_the_provider_once(env, monkeypatch):
    client, Session = env
    _, _, aid = make_case(Session)
    fake = FakeIdP()
    monkeypatch.setattr(actions, "get_idp", lambda: fake)
    client.post(f"/api/approvals/{aid}/approve", headers=SUP)
    client.post(f"/api/approvals/{aid}/approve", headers=SUP)
    assert len(fake.calls) == 1


def test_unreachable_provider_raises_unavailable():
    def handler(req):
        raise httpx.ConnectError("refused", request=req)

    idp, _ = adapter(handler)
    with pytest.raises(IdPUnavailable):
        idp.unlock("a@x.com", "k1")


@pytest.fixture()
def simulator(monkeypatch):
    sent = []
    monkeypatch.setattr(sim, "deliver", lambda t, d: sent.append((t, d)))
    sim.reset()
    sim.USERS["a@x.com"] = {"status": "locked", "reason": "too_many_failed_logins",
                            "failed_login_count": 6}
    idp = HttpIdP("http://testserver", sim.settings.idp_api_token,
                  client=TestClient(sim.app), sleep=lambda s: None)
    yield idp, sent
    sim.reset()


def test_simulator_replays_duplicate_requests(simulator):
    idp, sent = simulator
    first = idp.unlock("a@x.com", "k1")
    second = idp.unlock("a@x.com", "k1")
    assert first["replayed"] is False and second["replayed"] is True
    assert first["request_id"] == second["request_id"]
    assert sent == [("user.unlocked", {"email": "a@x.com"})]


def test_simulator_recovers_from_injected_faults(simulator):
    idp, _ = simulator
    sim.FAULTS["fail_next"] = 2
    out = idp.unlock("a@x.com", "k1")
    assert out["attempts"] == 3 and out["status"] == "active"
    assert [r["idempotency_key"] for r in sim.REQUESTS] == ["k1", "k1", "k1"]


def test_simulator_refuses_suspended_users(simulator):
    idp, _ = simulator
    sim.USERS["a@x.com"]["status"] = "suspended"
    with pytest.raises(IdPError):
        idp.unlock("a@x.com", "k1")


def test_provider_outage_fails_the_approval_safely(env, monkeypatch):
    client, Session = env
    cid, tid, aid = make_case(Session)

    def down(req):
        raise httpx.ConnectError("refused", request=req)

    idp, _ = adapter(down)
    monkeypatch.setattr(actions, "get_idp", lambda: idp)
    r = client.post(f"/api/approvals/{aid}/approve", headers=SUP)
    assert r.json()["status"] == "failed" and "unavailable" in r.json()["result"]["error"]
    with Session() as db:
        assert db.get(models.Customer, cid).account_status == "locked"
        assert db.get(models.Ticket, tid).status == "escalated"
    assert count_events(Session, "action_failed") == 1
