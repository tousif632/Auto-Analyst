"""Envelope Encryption (AES-256-GCM) with pluggable KMS adapter.

Every secret (BYO-LLM API key, customer DB credential, MFA seed) gets its own
random 256-bit Data Encryption Key (DEK). The DEK is encrypted by a Master Key
Encryption Key (KEK) managed by LocalMasterKeyAdapter (dev/on-prem) or cloud KMS
(AWS KMS / GCP KMS / HashiCorp Vault) in production.
"""
from __future__ import annotations

import base64
import json
import os
from abc import ABC, abstractmethod
from typing import Tuple

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # type: ignore

    _HAS_CRYPTO = True
except ImportError:  # pragma: no cover
    _HAS_CRYPTO = False


class KMSAdapter(ABC):
    @abstractmethod
    def wrap_dek(self, dek: bytes) -> str:
        """Encrypt a plaintext DEK and return base64-encoded ciphertext."""

    @abstractmethod
    def unwrap_dek(self, wrapped_dek_b64: str) -> bytes:
        """Decrypt a wrapped DEK back to plaintext bytes."""


class LocalMasterKeyAdapter(KMSAdapter):
    """AES-256-GCM KMS adapter for local dev & self-hosted Docker On-Prem edition."""

    def __init__(self, master_kek_hex: str) -> None:
        raw = bytes.fromhex(master_kek_hex.strip())
        if len(raw) != 32:
            raise ValueError("MASTER_KEK_HEX must be exactly 32 bytes (64 hex chars).")
        if not _HAS_CRYPTO:
            raise RuntimeError("cryptography package is required for AES-256-GCM encryption.")
        self._aead = AESGCM(raw)

    def wrap_dek(self, dek: bytes) -> str:
        nonce = os.urandom(12)
        ct = self._aead.encrypt(nonce, dek, b"auto-analyst-dek-v1")
        return base64.b64encode(nonce + ct).decode("ascii")

    def unwrap_dek(self, wrapped_dek_b64: str) -> bytes:
        blob = base64.b64decode(wrapped_dek_b64.encode("ascii"))
        nonce, ct = blob[:12], blob[12:]
        return self._aead.decrypt(nonce, ct, b"auto-analyst-dek-v1")


class EnvelopeCipher:
    """Encrypts/decrypts JSON-safe or text secrets using per-record random DEKs."""

    def __init__(self, kms: KMSAdapter) -> None:
        if not _HAS_CRYPTO:
            raise RuntimeError("cryptography package is required for EnvelopeCipher.")
        self._kms = kms

    def encrypt(self, plaintext: str, aad: str = "") -> str:
        dek = os.urandom(32)
        nonce = os.urandom(12)
        aes = AESGCM(dek)
        ct = aes.encrypt(nonce, plaintext.encode("utf-8"), aad.encode("utf-8") or None)
        envelope = {
            "v": 1,
            "alg": "AES-256-GCM",
            "dek": self._kms.wrap_dek(dek),
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "ct": base64.b64encode(ct).decode("ascii"),
        }
        return json.dumps(envelope, separators=(",", ":"))

    def decrypt(self, envelope_json: str, aad: str = "") -> str:
        envelope = json.loads(envelope_json)
        if envelope.get("v") != 1:
            raise ValueError(f"Unsupported envelope version: {envelope.get('v')}")
        dek = self._kms.unwrap_dek(envelope["dek"])
        nonce = base64.b64decode(envelope["nonce"].encode("ascii"))
        ct = base64.b64decode(envelope["ct"].encode("ascii"))
        aes = AESGCM(dek)
        pt = aes.decrypt(nonce, ct, aad.encode("utf-8") or None)
        return pt.decode("utf-8")

    def encrypt_json(self, payload: dict, aad: str = "") -> str:
        return self.encrypt(json.dumps(payload, separators=(",", ":")), aad=aad)

    def decrypt_json(self, envelope_json: str, aad: str = "") -> dict:
        return json.loads(self.decrypt(envelope_json, aad=aad))
