"""Fake support platform: sends one signed ticket to Ramp's intake webhook."""
import hashlib
import hmac
import json
import os
import time

import httpx

from app.config import settings

URL = os.getenv("RAMP_URL", "http://127.0.0.1:8000/webhooks/tickets")


def send(payload: dict) -> None:
    raw = json.dumps(payload).encode()
    ts = str(int(time.time()))
    sig = hmac.new(settings.webhook_secret.encode(), ts.encode() + b"." + raw,
                   hashlib.sha256).hexdigest()
    r = httpx.post(URL, content=raw, headers={
        "Content-Type": "application/json",
        "X-Timestamp": ts, "X-Signature": f"sha256={sig}"})
    print(r.status_code, r.json())


if __name__ == "__main__":
    send({"external_id": "ZD-1001", "account_email": "omar@example.com",
          "sender_email": "omar@example.com", "subject": "Locked out again",
          "body": "Tried too many passwords, please unlock me."})
