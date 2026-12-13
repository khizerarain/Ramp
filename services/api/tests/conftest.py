import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import Base, get_db
from app.main import app


@pytest.fixture(autouse=True)
def mock_idp(monkeypatch):
    # Tests must not depend on IDP_PROVIDER in the developer's .env.
    monkeypatch.setattr(settings, "idp_provider", "mock")


TEST_DB = os.getenv("TEST_DATABASE_URL", "sqlite://")


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "dev")  # these tests use the X-User stand-in
    if TEST_DB.startswith("sqlite"):
        engine = create_engine(TEST_DB, connect_args={"check_same_thread": False},
                               poolclass=StaticPool)
    else:
        engine = create_engine(TEST_DB)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    yield TestClient(app), Session  # no "with": skips the real-DB lifespan
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()
