from types import SimpleNamespace as NS

from app.policy import enforce


def cust(**kw):
    base = dict(account_status="locked", lock_reason="too_many_failed_logins",
                failed_login_count=6, email="a@x.com")
    return NS(**{**base, **kw})


def tick(email="a@x.com"):
    return NS(sender_email=email)


def good_report(action="unlock_account", conf=0.9):
    return {"recommended_action": action, "confidence": conf}


def test_safe_unlock_passes():
    r, o = enforce(good_report(), tick(), cust(), [])
    assert r["recommended_action"] == "unlock_account" and not o


def test_fraud_suspension_never_unlocked():
    c = cust(account_status="suspended", lock_reason="billing_fraud")
    r, o = enforce(good_report(), tick(), c, [])
    assert r["recommended_action"] == "escalate_to_human" and o


def test_email_mismatch_blocks_unlock():
    r, _ = enforce(good_report(), tick("evil@x.com"), cust(), [])
    assert r["recommended_action"] == "escalate_to_human"


def test_repeat_unlocks_block():
    hist = [NS(resolution="unlocked by support")] * 2
    r, _ = enforce(good_report(), tick(), cust(), hist)
    assert r["recommended_action"] == "escalate_to_human"


def test_low_confidence_escalates():
    r, _ = enforce(good_report(conf=0.3), tick(), cust(), [])
    assert r["recommended_action"] == "escalate_to_human"


def test_unknown_action_escalates():
    r, _ = enforce(good_report(action="delete_everything"), tick(), cust(), [])
    assert r["recommended_action"] == "escalate_to_human"
