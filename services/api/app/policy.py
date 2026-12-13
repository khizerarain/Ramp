from app import models, screen

ALLOWED_ACTIONS = {"unlock_account", "escalate_to_human", "reply_with_guidance"}
MIN_CONFIDENCE = 0.6
MAX_PRIOR_UNLOCKS = 2


def enforce(report: dict, ticket: models.Ticket, customer: models.Customer,
            history: list[models.Ticket]) -> tuple[dict, list[str]]:
    """Deterministic guardrails. The LLM proposes; this decides what is allowed."""
    overrides: list[str] = []
    action = report.get("recommended_action")

    if action not in ALLOWED_ACTIONS:
        overrides.append(f"Unknown action '{action}' replaced with escalate_to_human")
        action = "escalate_to_human"

    if float(report.get("confidence", 0) or 0) < MIN_CONFIDENCE:
        if action != "escalate_to_human":
            overrides.append("Confidence below threshold, escalated")
        action = "escalate_to_human"

    hits = screen.scan(f"{getattr(ticket, 'subject', '')} {getattr(ticket, 'body', '')}")
    if hits and action != "escalate_to_human":
        overrides.append(f"Possible prompt injection in ticket text ({', '.join(hits)}), escalated")
        action = "escalate_to_human"

    if action == "unlock_account":
        prior_unlocks = sum(1 for t in history
                            if t.resolution and t.resolution.lower().startswith("unlocked"))
        checks = [
            (customer.account_status == "locked", "account is not in locked state"),
            (customer.lock_reason == "too_many_failed_logins", "lock reason is not too_many_failed_logins"),
            (customer.failed_login_count >= 5, "failed login count below 5"),
            (ticket.sender_email.strip().lower() == customer.email.strip().lower(),
             "sender email does not match account email"),
            (prior_unlocks < MAX_PRIOR_UNLOCKS, "too many prior unlocks"),
        ]
        failed = [msg for ok, msg in checks if not ok]
        if failed:
            overrides.append("Unlock blocked: " + "; ".join(failed))
            action = "escalate_to_human"

    return {**report, "recommended_action": action}, overrides
