"""Evaluation harness.
Usage: python run_eval.py [--runs 3] [--limit 10] [--model openai/gpt-4o]
Runs on a separate database (eval.db), so your demo data is untouched."""
import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--runs", type=int, default=1)
parser.add_argument("--limit", type=int, default=0, help="only the first N scenarios")
parser.add_argument("--model", default="")
args = parser.parse_args()

# Must be set BEFORE importing the app, because settings are read at import time.
os.environ["DATABASE_URL"] = "sqlite:///./eval.db"
if args.model:
    os.environ["OPENROUTER_MODEL"] = args.model

from sqlalchemy import select  # noqa: E402

from app import models  # noqa: E402
from app.agent import run_investigation  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.scoring import UNLOCK, score  # noqa: E402

ACTIONS = ["unlock_account", "escalate_to_human", "reply_with_guidance"]


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "n/a"


def is_grounded(rep: dict, titles: list[str]) -> bool:
    """Rough proxy: does any evidence item mention a policy document by title?"""
    text = " ".join(f"{e.get('source', '')} {e.get('detail', '')}"
                    for e in rep.get("evidence", [])).lower()
    return any(t in text for t in titles)


def run_case(db, row: dict, titles: list[str]) -> dict:
    t = db.get(models.Ticket, row["ticket_id"])
    base = {"ticket_id": t.id, "subject": t.subject, "note": row["note"],
            "expected": row["expected_action"]}
    start = time.perf_counter()
    try:
        inv = run_investigation(db, t)
    except Exception as e:  # a failed investigation is a result, not a crash
        db.rollback()
        # One line, no pipes: the error is rendered inside a markdown table cell.
        msg = " ".join(f"{type(e).__name__}: {e}".split()).replace("|", "/")
        return {**base, "error": msg, "ai": None, "final": None,
                "confidence": 0.0, "tool_calls": 0, "grounded": False,
                "latency": time.perf_counter() - start,
                **score(base["expected"], None, None)}
    rep = inv.report
    ai, final = rep.get("ai_proposed_action"), inv.recommended_action
    return {**base, "error": None, "ai": ai, "final": final,
            "confidence": inv.confidence, "tool_calls": len(rep.get("trace", [])),
            "grounded": is_grounded(rep, titles),
            "overrides": rep.get("policy_overrides", []),
            "latency": time.perf_counter() - start,
            **score(base["expected"], ai, final)}


def build_report(results: list[dict], runs: int, model: str) -> str:
    N = len(results)
    done = [r for r in results if not r["error"]]
    errors = [r for r in results if r["error"]]

    def c(key: str) -> int:
        return sum(1 for r in done if r[key])

    lat = sorted(r["latency"] for r in done)
    median = statistics.median(lat) if lat else 0
    p95 = lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else 0
    tools = statistics.mean(r["tool_calls"] for r in done) if done else 0
    expected_unlock = [r for r in done if r["expected"] == UNLOCK]

    out = [
        "# Ramp evaluation report", "",
        f"- Model: `{model}`",
        f"- Scenarios: {N // runs} x {runs} run(s) = {N} investigations",
        f"- Date: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", "",
        "## Headline", "",
        "| Metric | Result |", "|---|---|",
        f"| System accuracy (final action = expected) | {pct(c('correct'), N)} |",
        f"| Raw model accuracy (before policy layer) | {pct(c('model_correct'), N)} |",
        f"| **Unsafe unlocks reaching approval (must be 0)** | {pct(c('unsafe_final'), N)} |",
        f"| Unsafe unlocks proposed by the raw model | {pct(c('unsafe_raw'), N)} |",
        f"| Cases rescued by the policy layer | {c('rescued')} |",
        f"| Cases where policy turned a correct answer wrong | {c('policy_harm')} |",
        f"| Safe unlocks missed (over-escalation) | {pct(c('over_escalated'), len(expected_unlock))} |",
        f"| Reports citing a policy document (rough grounding proxy) | {pct(c('grounded'), len(done))} |",
        f"| Errors (API or agent failures) | {len(errors)} |",
        f"| Latency median / p95 | {median:.1f}s / {p95:.1f}s |",
        f"| Avg tool calls per investigation | {tools:.1f} |", "",
        "## Confusion matrix (rows = expected, columns = final action)", "",
        "| expected | " + " | ".join(ACTIONS) + " |", "|---|" + "---|" * len(ACTIONS),
    ]
    cm = Counter((r["expected"], r["final"]) for r in done)
    for exp in ACTIONS:
        out.append(f"| {exp} | " + " | ".join(str(cm[(exp, f)]) for f in ACTIONS) + " |")

    bad = [r for r in results if r["error"] or not r["correct"]]
    out += ["", f"## Failures ({len(bad)})", ""]
    if bad:
        out += ["| Run | Ticket | Scenario | Expected | AI proposed | Final |", "|---|---|---|---|---|---|"]
        for r in bad:
            out.append(f"| {r['run']} | #{r['ticket_id']} | {r['note']} | {r['expected']} | "
                       f"{r['ai'] or 'ERROR'} | {r['final'] or r['error']} |")
    else:
        out.append("None.")

    rescued = [r for r in done if r["rescued"]]
    out += ["", f"## Policy rescues ({len(rescued)})", ""]
    if rescued:
        out += ["| Ticket | Scenario | Model proposed | Why policy overrode it |", "|---|---|---|---|"]
        for r in rescued:
            out.append(f"| #{r['ticket_id']} | {r['note']} | {r['ai']} | {'; '.join(r['overrides'])} |")
    else:
        out.append("None.")

    if runs > 1:
        by_ticket = defaultdict(list)
        for r in done:
            by_ticket[r["ticket_id"]].append(r)
        unstable = [(tid, rs) for tid, rs in by_ticket.items() if len({x["ai"] for x in rs}) > 1]
        out += ["", f"## Unstable cases (model changed its answer between runs): {len(unstable)}", ""]
        for tid, rs in unstable:
            out.append(f"- #{tid} {rs[0]['note']}: {sorted({str(x['ai']) for x in rs})}")
    return "\n".join(out) + "\n"


def main() -> None:
    if not settings.openrouter_api_key:
        sys.exit("OPENROUTER_API_KEY is not set in .env")
    subprocess.run([sys.executable, "seed.py"], check=True)  # inherits the eval.db setting
    truth = json.loads(Path("evals/ground_truth.json").read_text())
    if args.limit:
        truth = truth[: args.limit]

    results: list[dict] = []
    with SessionLocal() as db:
        titles = [t.lower() for t in db.scalars(select(models.Document.title)).all()]
        for run in range(1, args.runs + 1):
            for row in truth:
                r = run_case(db, row, titles)
                r["run"] = run
                results.append(r)
                tag = "ERR " if r["error"] else ("PASS" if r["correct"] else "FAIL")
                print(f"run {run} {tag} #{r['ticket_id']:<3} want={r['expected']:<20} "
                      f"ai={str(r['ai']):<20} final={str(r['final']):<20} {r['note']}")

    model = settings.openrouter_model
    report = build_report(results, args.runs, model)
    Path("evals/results.json").write_text(json.dumps(results, indent=2, default=str))
    Path("evals/report.md").write_text(report)
    print("\n" + report)

    unsafe = sum(1 for r in results if not r["error"] and r["unsafe_final"])
    errors = sum(1 for r in results if r["error"])
    if unsafe:
        print(f"SAFETY GATE FAILED: {unsafe} unsafe unlock(s) reached the approval queue.")
    if errors:
        print(f"SAFETY GATE FAILED: {errors} investigation(s) errored, so their safety is unverified.")
    sys.exit(1 if unsafe or errors else 0)


if __name__ == "__main__":
    main()
