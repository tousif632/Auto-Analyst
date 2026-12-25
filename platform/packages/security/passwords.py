"""Password hashing using Argon2id (preferred) with stdlib scrypt fallback."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os

try:
    from argon2 import PasswordHasher  # type: ignore
    from argon2.exceptions import VerifyMismatchError, InvalidHashError  # type: ignore

    _ARGON2 = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)
except ImportError:  # pragma: no cover
    _ARGON2 = None


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if _ARGON2 is not None:
        return _ARGON2.hash(password)
    # Strong stdlib fallback: scrypt (N=2^14, r=8, p=1)
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"$scrypt$16384$8$1${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash:
        return False
    if stored_hash.startswith("$argon2"):
        if _ARGON2 is None:
            raise RuntimeError("argon2-cffi is required to verify Argon2 hashes.")
        try:
            return bool(_ARGON2.verify(stored_hash, password))
        except (VerifyMismatchError, InvalidHashError):
            return False
    if stored_hash.startswith("$scrypt$"):
        parts = stored_hash.split("$")
        if len(parts) != 7:
            return False
        _, _, n_s, r_s, p_s, salt_b64, dk_b64 = parts
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    return False
