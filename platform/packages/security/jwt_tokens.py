"""Ed25519 (EdDSA) JWT Access Tokens + Rotating Opaque Refresh Tokens.

No external JWT dependency required — built cleanly on `cryptography` Ed25519
with RFC 7515 compact serialization (base64url header.payload.signature).
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from typing import Any, Dict, Optional, Tuple

try:
    from cryptography.exceptions import InvalidSignature  # type: ignore
    from cryptography.hazmat.primitives import serialization  # type: ignore
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (  # type: ignore
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )

    _HAS_ED25519 = True
except ImportError:  # pragma: no cover
    _HAS_ED25519 = False


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def generate_ed25519_keypair_b64() -> Tuple[str, str]:
    """Generate a new Ed25519 PEM keypair encoded as base64 strings for env config."""
    if not _HAS_ED25519:
        raise RuntimeError("cryptography package is required for Ed25519 keys.")
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    priv_pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = pub.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return base64.b64encode(priv_pem).decode("ascii"), base64.b64encode(pub_pem).decode("ascii")


def generate_refresh_token() -> str:
    """Return a cryptographically strong opaque refresh token (48 bytes URL-safe)."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Store only the SHA-256 hash of refresh tokens in the database."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class TokenService:
    """Signs & verifies short-lived EdDSA (Ed25519) JWT tokens."""

    def __init__(
        self,
        private_key_b64: Optional[str] = None,
        public_key_b64: Optional[str] = None,
        issuer: str = "auto-analyst",
    ) -> None:
        if not _HAS_ED25519:
            raise RuntimeError("cryptography package is required for TokenService.")
        self._issuer = issuer
        self._private_key: Optional[Ed25519PrivateKey] = None
        self._public_key: Optional[Ed25519PublicKey] = None

        if private_key_b64:
            priv_pem = base64.b64decode(private_key_b64.encode("ascii"))
            loaded = serialization.load_pem_private_key(priv_pem, password=None)
            if not isinstance(loaded, Ed25519PrivateKey):
                raise ValueError("Private key must be Ed25519.")
            self._private_key = loaded
            self._public_key = loaded.public_key()

        if public_key_b64:
            pub_pem = base64.b64decode(public_key_b64.encode("ascii"))
            loaded_pub = serialization.load_pem_public_key(pub_pem)
            if not isinstance(loaded_pub, Ed25519PublicKey):
                raise ValueError("Public key must be Ed25519.")
            self._public_key = loaded_pub

    def sign(self, claims: Dict[str, Any], ttl_seconds: int = 900) -> str:
        if self._private_key is None:
            raise RuntimeError("Private key not loaded; signing disabled.")
        now = int(time.time())
        payload = {
            **claims,
            "iss": self._issuer,
            "iat": now,
            "exp": now + ttl_seconds,
        }
        header_b64 = _b64u_encode(json.dumps({"alg": "EdDSA", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
        payload_b64 = _b64u_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        sig = self._private_key.sign(signing_input)
        return f"{header_b64}.{payload_b64}.{_b64u_encode(sig)}"

    def verify(self, token: str) -> Dict[str, Any]:
        if self._public_key is None:
            raise RuntimeError("Public key not loaded; verification disabled.")
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Invalid JWT format.")
        header_b64, payload_b64, sig_b64 = parts
        header = json.loads(_b64u_decode(header_b64))
        if header.get("alg") != "EdDSA":
            raise ValueError(f"Rejected JWT algorithm: {header.get('alg')}")
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        try:
            self._public_key.verify(_b64u_decode(sig_b64), signing_input)
        except InvalidSignature as exc:
            raise ValueError("Invalid JWT signature.") from exc

        payload = json.loads(_b64u_decode(payload_b64))
        if payload.get("iss") != self._issuer:
            raise ValueError("Invalid JWT issuer.")
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("JWT has expired.")
        return payload
