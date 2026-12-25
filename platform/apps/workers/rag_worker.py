"""Async RAG Ingestion Worker — mandatory PII redaction BEFORE chunking & embedding."""
from __future__ import annotations

from typing import Dict, List

from packages.security import PIIRedactor


class RAGIngestionWorker:
    def __init__(self, chunk_size: int = 800, overlap: int = 100) -> None:
        self.chunk_size = chunk_size
        self.overlap = overlap
        self.redactor = PIIRedactor()

    def chunk_and_redact(self, text: str, org_id: str, workspace_id: str, source_name: str, allowed_roles: List[str]) -> Dict:
        redacted = self.redactor.redact_text(text)
        clean = redacted.text
        chunks = []
        step = max(1, self.chunk_size - self.overlap)
        for start in range(0, len(clean), step):
            piece = clean[start : start + self.chunk_size].strip()
            if not piece:
                continue
            chunks.append({
                "org_id": org_id,
                "workspace_id": workspace_id,
                "source_name": source_name,
                "content_redacted": piece,
                "allowed_roles": allowed_roles,
                "pii_redacted": True,
            })
        return {
            "chunks": chunks,
            "pii_entities_redacted": redacted.redacted_count,
            "entity_counts": redacted.entity_counts,
        }
