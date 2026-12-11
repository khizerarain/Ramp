"""Load Ramp's customers into the simulated identity provider (run after seed.py)."""
from urllib.parse import quote

import httpx
from sqlalchemy import select

from app import models
from app.config import settings
from app.db import SessionLocal

with SessionLocal() as db:
    customers = db.scalars(select(models.Customer)).all()
    for c in customers:
        r = httpx.put(f"{settings.idp_base_url}/admin/users/{quote(c.email, safe='')}", json={
            "status": c.account_status, "reason": c.lock_reason,
            "failed_login_count": c.failed_login_count}, timeout=5)
        r.raise_for_status()
print(f"Synced {len(customers)} customers to {settings.idp_base_url}")
