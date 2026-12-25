"""Base interfaces for all database & commerce platform connectors."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ConnectionCheckResult:
    ok: bool
    read_only_verified: bool
    tables_count: int = 0
    error_redacted: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseConnector(ABC):
    @abstractmethod
    def test_connection(self) -> ConnectionCheckResult:
        """Verify reachability and read-only safety."""

    @abstractmethod
    def fetch_schema_metadata(self) -> Dict[str, List[Dict[str, str]]]:
        """Return ONLY table/column names, types, and PII sensitivity tags (NO sample rows!)."""
