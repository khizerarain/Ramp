"""HMAC webhook signatures, Stripe-style: header "t=<unix>,v1=<hex>" over "<t>.<body>"."""
import hashlib
import hmac
import time

SIGNATURE_HEADER = "X-Idp-Signature"
MAX_AGE_SECONDS = 300


class SignatureError(Exception):
    pass


def _digest(secret: str, timestamp: int, body: bytes) -> str:
    msg = f"{timestamp}.".encode() + body
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def sign(secret: str, body: bytes, timestamp: int | None = None) -> str:
    ts = int(time.time()) if timestamp is None else timestamp
    return f"t={ts},v1={_digest(secret, ts, body)}"


def verify(secret: str, body: bytes, header: str, now: float | None = None) -> None:
    try:
        parts = dict(p.split("=", 1) for p in header.split(","))
        ts, sig = int(parts["t"]), parts["v1"]
    except (KeyError, ValueError):
        raise SignatureError("malformed signature header")
    if abs((time.time() if now is None else now) - ts) > MAX_AGE_SECONDS:
        raise SignatureError("signature timestamp outside tolerance (possible replay)")
    if not hmac.compare_digest(sig, _digest(secret, ts, body)):
        raise SignatureError("signature mismatch")
