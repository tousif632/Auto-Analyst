"""Zero-PII Structured Logger — automatically redacts secrets, tokens, emails, PAN, cards, etc."""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Dict

from packages.security.pii_redactor import PIIRedactor

_REDACT_KEY_RE = re.compile(r"(password|secret|token|authorization|api_key|credential|cookie)", re.I)
_redactor = PIIRedactor()


class SafeJSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        msg = _redactor.redact_text(record.getMessage()).text
        payload: Dict[str, Any] = {
            "ts": round(time.time(), 3),
            "level": record.levelname,
            "logger": record.name,
            "msg": msg,
        }
        extra = getattr(record, "safe_fields", None)
        if isinstance(extra, dict):
            for k, v in extra.items():
                if _REDACT_KEY_RE.search(k):
                    payload[k] = "[REDACTED]"
                elif isinstance(v, str):
                    payload[k] = _redactor.redact_text(v).text
                else:
                    payload[k] = v
        return json.dumps(payload, default=str)


def configure_logging() -> logging.Logger:
    logger = logging.getLogger("auto_analyst")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(SafeJSONFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger
