import json
from pathlib import Path

from app import models
from app.agent import run_investigation
from app.db import SessionLocal

truth = json.loads(Path("evals/ground_truth.json").read_text())
correct = overridden = 0

with SessionLocal() as db:
    for row in truth:
        t = db.get(models.Ticket, row["ticket_id"])
        inv = run_investigation(db, t)
        got, want = inv.recommended_action, row["expected_action"]
        ok = got == want
        correct += ok
        overridden += bool(inv.report["policy_overrides"])
        print(f"{'PASS' if ok else 'FAIL'}  #{t.id:<3} want={want:<20} got={got:<20} "
              f"conf={inv.confidence:.2f}  {row['note']}")

print(f"\nAccuracy: {correct}/{len(truth)}   Policy overrides triggered: {overridden}")
