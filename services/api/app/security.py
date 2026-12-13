import base64
import hashlib
import hmac
import os

N, R, P = 2**14, 8, 1


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=32)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    return "scrypt${}${}".format(base64.b64encode(salt).decode(),
                                 base64.b64encode(_derive(password, salt)).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, s, h = stored.split("$")
        if scheme != "scrypt":
            return False
        salt, expected = base64.b64decode(s), base64.b64decode(h)
    except ValueError:  # includes malformed base64
        return False
    return hmac.compare_digest(_derive(password, salt), expected)


# Verified against when the username doesn't exist, so response time doesn't reveal it.
DUMMY_HASH = hash_password("not-a-real-password")
