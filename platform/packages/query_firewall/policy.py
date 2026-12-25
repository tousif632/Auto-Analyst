"""Privacy Mode Policy Engine — controls exactly what (if anything) leaves to an LLM."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List

from packages.security.pii_redactor import PIIRedactor


class PrivacyMode(str, Enum):
    BLIND = "blind"                     # External LLM sees schema metadata ONLY; zero rows/values
    AGGREGATE_ONLY = "aggregate_only"   # External LLM sees scrubbed aggregate KPIs ONLY
    LOCAL_AIRGAPPED = "local_airgapped" # Local Ollama/vLLM; zero bytes leave customer network


@dataclass
class SafeLLMResponsePayload:
    """Data payload safe to send to an LLM (or empty in Blind Mode)."""
    send_to_llm: bool
    summary_for_llm: Dict[str, Any]
    pii_items_redacted: int


class PrivacyPolicyEngine:
    def __init__(self) -> None:
        self._redactor = PIIRedactor()

    def prepare_for_narration(
        self,
        mode: PrivacyMode,
        rows: List[Dict[str, Any]],
        max_aggregate_groups: int = 20,
    ) -> SafeLLMResponsePayload:
        if mode == PrivacyMode.BLIND:
            # Strictest guarantee: external LLM NEVER receives a single cell or metric value!
            return SafeLLMResponsePayload(
                send_to_llm=False,
                summary_for_llm={},
                pii_items_redacted=0,
            )

        # In Aggregate-Only or Local mode: scrub PII and cap row count
        scrubbed_rows: List[Dict[str, Any]] = []
        total_redacted = 0
        for row in rows[:max_aggregate_groups]:
            clean_row, count = self._redactor.redact_dict(row)
            scrubbed_rows.append(clean_row)
            total_redacted += count

        return SafeLLMResponsePayload(
            send_to_llm=True,
            summary_for_llm={
                "row_count": len(rows),
                "shown_groups": len(scrubbed_rows),
                "aggregated_results": scrubbed_rows,
            },
            pii_items_redacted=total_redacted,
        )

    def sanitize_schema_metadata(self, tables_schema: Dict[str, List[Dict[str, Any]]]) -> Dict[str, List[Dict[str, str]]]:
        """Strip sample values or sensitive comments before showing schema metadata to an LLM."""
        safe: Dict[str, List[Dict[str, str]]] = {}
        for table_name, cols in tables_schema.items():
            safe_cols: List[Dict[str, str]] = []
            for col in cols:
                pii_tag = str(col.get("pii_tag", "NONE"))
                if pii_tag == "PII_FORBID":
                    # Completely hide secret/credential columns even from schema prompt!
                    continue
                safe_cols.append({
                    "name": str(col["name"]),
                    "type": str(col.get("type", "unknown")),
                    "pii_tag": pii_tag,
                })
            safe[table_name] = safe_cols
        return safe
