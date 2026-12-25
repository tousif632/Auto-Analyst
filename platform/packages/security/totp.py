"""Pure-Python RFC 6238 TOTP (Google Authenticator / Authy) — zero extra dependencies."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote


def generate_totp_secret() -> str:
    """Return a random 160-bit Base32 secret suitable for authenticator apps."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def build_otpauth_uri(secret: str, account_email: str, issuer: str = "Auto Analyst") -> str:
    label = quote(f"{issuer}:{account_email}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"


def _hotp(secret: str, counter: int, digits: int = 6) -> str:
    padded = secret.upper() + "=" * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return str(code_int).zfill(digits)


def generate_totp_code(secret: str, at_time: float | None = None, step: int = 30) -> str:
    ts = int(at_time if at_time is not None else time.time())
    return _hotp(secret, ts // step)


def verify_totp_code(secret: str, code: str, window: int = 1, step: int = 30) -> bool:
    cleaned = code.strip().replace(" ", "")
    if len(cleaned) != 6 or not cleaned.isdigit():
        return False
    now_counter = int(time.time()) // step
    for delta in range(-window, window + 1):
        expected = _hotp(secret, now_counter + delta)
        if hmac.compare_digest(expected, cleaned):
            return True
    return False
