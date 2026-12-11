from app import models
from app.db import Base, SessionLocal, engine

Base.metadata.drop_all(engine)
Base.metadata.create_all(engine)

with SessionLocal() as db:
    c = models.Customer(
        email="sara@example.com", name="Sara Khan",
        account_status="locked", lock_reason="too_many_failed_logins",
        failed_login_count=6,
    )
    db.add(c)
    db.flush()
    db.add(models.Ticket(
        customer_id=c.id,
        subject="Can't access my account",
        body="I've contacted support twice and nobody fixed it. Urgent.",
    ))
    db.commit()
print("Seeded.")
