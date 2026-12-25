"""PII Redaction & Column Sensitivity Classification (India + Global).

Used in two critical places:
1. BEFORE text/documents are embedded into the RAG vector store.
2. BEFORE any query summary/narration is sent to an external LLM.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Pattern, Tuple

# Order matters: more specific patterns run first to prevent partial masking.
_PII_PATTERNS: List[Tuple[str, Pattern[str], str]] = [
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[EMAIL]"),
    ("GSTIN", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z]{1}[A-Z\d]{1}Z[A-Z\d]{1}\b"), "[GSTIN]"),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]{1}\b"), "[PAN]"),
    ("AADHAAR", re.compile(r"\b[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b"), "[AADHAAR]"),
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[SSN]"),
    ("CARD", re.compile(r"\b(?:\d{4}[\s-]?){3}\d{4}\b"), "[CARD]"),
    ("UPI", re.compile(r"\b[a-zA-Z0-9._-]{2,256}@(?:upi|ybl|okaxis|okhdfcbank|okicici|oksbi|paytm|ibl|axl)\b", re.I), "[UPI_ID]"),
    ("PHONE", re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3,5}\)?[\s-]?)?\d{3,5}[\s-]?\d{4,5}(?!\w)"), "[PHONE]"),
    ("IPV4", re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\b"), "[IP]"),
]

# Keywords marking sensitive database columns that MUST be blocked or masked.
_FORBIDDEN_COL_KEYWORDS = {
    "password", "passwd", "pwd", "password_hash", "secret", "api_key", "apikey",
    "access_token", "refresh_token", "private_key", "ssn", "social_security",
    "aadhaar", "aadhar", "pan", "pan_number", "card_number", "cvv", "cvc",
    "bank_account", "ifsc", "routing_number", "iban", "mfa_secret",
}

_MASK_COL_KEYWORDS = {
    "email", "e_mail", "phone", "mobile", "cell", "telephone", "whatsapp",
    "address", "street", "home_address", "shipping_address", "billing_address",
    "first_name", "last_name", "full_name", "customer_name", "buyer_name",
    "dob", "date_of_birth", "birth_date", "gstin", "tax_id", "upi", "upi_id",
    "ip_address", "passport", "license_no",
}


def _looks_like_real_phone(matched: str) -> bool:
    digits = re.sub(r"\D", "", matched)
    return 10 <= len(digits) <= 13


def _luhn_valid(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


@dataclass
class RedactionResult:
    text: str
    redacted_count: int
    entity_counts: Dict[str, int] = field(default_factory=dict)

    @property
    def had_pii(self) -> bool:
        return self.redacted_count > 0


class PIIRedactor:
    """Fast, deterministic PII redactor with optional Microsoft Presidio upgrade hook."""

    def __init__(self, use_presidio: bool = False) -> None:
        self._presidio_analyzer = None
        if use_presidio:
            try:
                from presidio_analyzer import AnalyzerEngine  # type: ignore

                self._presidio_analyzer = AnalyzerEngine()
            except ImportError:
                self._presidio_analyzer = None

    def redact_text(self, text: str) -> RedactionResult:
        if not text:
            return RedactionResult(text=text, redacted_count=0)

        output = text
        counts: Dict[str, int] = {}

        for label, pattern, placeholder in _PII_PATTERNS:
            def _replace(match: re.Match[str], _label: str = label, _ph: str = placeholder) -> str:
                raw = match.group(0)
                if _label == "PHONE" and not _looks_like_real_phone(raw):
                    return raw
                if _label == "CARD":
                    digits = re.sub(r"\D", "", raw)
                    # Only mask 16-digit blocks if Luhn valid OR formatted with separators
                    if not (_luhn_valid(digits) or "-" in raw or " " in raw):
                        return raw
                counts[_label] = counts.get(_label, 0) + 1
                return _ph

            output = pattern.sub(_replace, output)

        total = sum(counts.values())
        return RedactionResult(text=output, redacted_count=total, entity_counts=counts)

    def redact_dict(self, data: Dict[str, object]) -> Tuple[Dict[str, object], int]:
        """Redact PII inside dictionary keys (by column sensitivity) and string values."""
        redacted: Dict[str, object] = {}
        total = 0
        for key, value in data.items():
            tag = classify_column_pii(key)
            if tag == "PII_FORBID":
                redacted[key] = "[REDACTED_SECRET]"
                total += 1
            elif tag == "PII_MASK":
                redacted[key] = "[REDACTED_PII]"
                total += 1
            elif isinstance(value, str):
                res = self.redact_text(value)
                redacted[key] = res.text
                total += res.redacted_count
            elif isinstance(value, dict):
                nested, cnt = self.redact_dict(value)
                redacted[key] = nested
                total += cnt
            else:
                redacted[key] = value
        return redacted, total


def classify_column_pii(column_name: str) -> str:
    """Classify a column name into NONE, PII_MASK, or PII_FORBID."""
    normalized = re.sub(r"[^a-z0-9_]+", "_", column_name.strip().lower()).strip("_")
    parts = set(normalized.split("_"))

    if normalized in _FORBIDDEN_COL_KEYWORDS or any(k in normalized for k in (
        "password", "passwd", "secret", "api_key", "private_key", "aadhaar", "aadhar", "ssn", "cvv", "access_token", "refresh_token", "card_number"
    )) or (parts & {"pan", "pwd", "cvc", "iban", "ifsc"}):
        return "PII_FORBID"

    if normalized in _MASK_COL_KEYWORDS or any(k in normalized for k in (
        "email", "phone", "mobile", "address", "gstin", "birth", "passport", "whatsapp", "upi_id", "customer_name", "buyer_name"
    )) or (parts & {"email", "phone", "mobile", "dob", "upi", "address"}):
        return "PII_MASK"

    return "NONE"
