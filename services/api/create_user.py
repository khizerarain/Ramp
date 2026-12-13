import getpass
import sys

from sqlalchemy import select

from app import models
from app.db import SessionLocal
from app.security import hash_password

ROLES = {"agent", "supervisor"}

if len(sys.argv) != 3 or sys.argv[2] not in ROLES:
    sys.exit("usage: python create_user.py <username> <agent|supervisor>")
name = sys.argv[1].strip().lower()
pw = getpass.getpass("Password (min 12 chars): ")
if len(pw) < 12 or pw != getpass.getpass("Repeat: "):
    sys.exit("Password too short or does not match.")
with SessionLocal() as db:
    if db.scalar(select(models.User).where(models.User.username == name)):
        sys.exit("User already exists.")
    db.add(models.User(username=name, role=sys.argv[2], password_hash=hash_password(pw)))
    db.commit()
print(f"Created {name} ({sys.argv[2]}).")
