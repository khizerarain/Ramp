import base64
import json
import re
import time

import jwt
import pytest
from sqlalchemy import select

from app import auth, models
from app.config import settings
from app.main import app
from app.security import hash_password, verify_password
from tests.test_approvals import make_case

SECRET = "k" * 32
PW = "correct-horse-battery"


@pytest.fixture()
def jwt_env(env, monkeypatch):  # depends on env, so it runs after env sets dev mode
    monkeypatch.setattr(settings, "auth_mode", "jwt")
    monkeypatch.setattr(settings, "jwt_secret", SECRET)
    auth._fails.clear()
    return env


def add_user(Session, name, role, password=PW):
    with Session() as db:
        db.add(models.User(username=name, role=role, password_hash=hash_password(password)))
        db.commit()


def login(client, name, password=PW):
    return client.post("/api/auth/login", json={"username": name, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def token_for(name, secret=SECRET, exp_delta=600):
    now = int(time.time())
    return jwt.encode({"sub": name, "iat": now, "exp": now + exp_delta}, secret, algorithm="HS256")


def test_password_hashing():
    h = hash_password(PW)
    assert verify_password(PW, h) and not verify_password("wrong", h)
    assert not verify_password(PW, "garbage") and not verify_password(PW, "scrypt$!!$!!")


def test_login_success_and_token_works(jwt_env):
    client, Session = jwt_env
    add_user(Session, "james", "supervisor")
    r = login(client, "james")
    assert r.status_code == 200 and r.json()["role"] == "supervisor"
    assert client.get("/api/tickets", headers=bearer(r.json()["access_token"])).status_code == 200


def test_login_failures_are_indistinguishable(jwt_env):
    client, Session = jwt_env
    add_user(Session, "james", "supervisor")
    bad_pw = login(client, "james", "wrong-password")
    no_user = login(client, "nobody", "wrong-password")
    assert bad_pw.status_code == no_user.status_code == 401
    assert bad_pw.json() == no_user.json()


def test_login_throttle(jwt_env):
    client, Session = jwt_env
    add_user(Session, "james", "supervisor")
    for _ in range(5):
        assert login(client, "james", "wrong-password").status_code == 401
    assert login(client, "james").status_code == 429  # even the correct password


def test_expired_token_rejected(jwt_env):
    client, Session = jwt_env
    add_user(Session, "james", "supervisor")
    r = client.get("/api/tickets", headers=bearer(token_for("james", exp_delta=-10)))
    assert r.status_code == 401


def test_wrong_secret_rejected(jwt_env):
    client, Session = jwt_env
    add_user(Session, "james", "supervisor")
    r = client.get("/api/tickets", headers=bearer(token_for("james", secret="z" * 32)))
    assert r.status_code == 401


def test_alg_none_rejected(jwt_env):
    client, Session = jwt_env
    add_user(Session, "james", "supervisor")

    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()

    forged = f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64({'sub': 'james', 'exp': int(time.time()) + 600})}."
    assert client.get("/api/tickets", headers=bearer(forged)).status_code == 401


def test_role_comes_from_database(jwt_env):
    client, Session = jwt_env
    add_user(Session, "james", "supervisor")
    cid, _, aid = make_case(Session)
    token = login(client, "james").json()["access_token"]
    with Session() as db:  # demoted after the token was issued
        db.scalar(select(models.User).where(models.User.username == "james")).role = "agent"
        db.commit()
    assert client.post(f"/api/approvals/{aid}/approve", headers=bearer(token)).status_code == 403
    with Session() as db:
        assert db.get(models.Customer, cid).account_status == "locked"


def test_disabled_user_rejected(jwt_env):
    client, Session = jwt_env
    add_user(Session, "james", "supervisor")
    token = login(client, "james").json()["access_token"]
    with Session() as db:
        db.scalar(select(models.User).where(models.User.username == "james")).active = False
        db.commit()
    assert client.get("/api/tickets", headers=bearer(token)).status_code == 401


def test_every_api_route_requires_auth(jwt_env):
    client, _ = jwt_env
    checked = 0
    for route in app.routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api/") or path == "/api/auth/login":
            continue
        url = re.sub(r"\{[^}]+\}", "1", path)
        for method in route.methods - {"HEAD", "OPTIONS"}:
            r = client.request(method, url, json={} if method != "GET" else None)
            assert r.status_code == 401, f"{method} {path} is not protected"
            checked += 1
    assert checked >= 8


def test_dev_header_does_not_authenticate_in_jwt_mode(jwt_env):
    client, Session = jwt_env
    add_user(Session, "james", "supervisor")
    assert client.get("/api/tickets", headers={"X-User": "james"}).status_code == 401


def test_startup_config_checks(monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "dev")
    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(RuntimeError):
        auth.check_config()
    monkeypatch.setattr(settings, "auth_mode", "jwt")
    monkeypatch.setattr(settings, "jwt_secret", "short")
    with pytest.raises(RuntimeError):
        auth.check_config()
    monkeypatch.setattr(settings, "jwt_secret", SECRET)
    auth.check_config()  # a valid configuration passes
