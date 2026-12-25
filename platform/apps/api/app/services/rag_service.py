"""Tenant-Isolated RAG Service — mandatory PII redaction BEFORE chunking & RBAC pre-filtering."""
from __future__ import annotations

import re
from typing import Any, Dict, List

from app.core.security_deps import AuthContext
from app.core.state import AppState


def _tokenize(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 2}


class TenantRAGService:
    def __init__(self, state: AppState) -> None:
        self.state = state

    def ingest_document(
        self,
        ctx: AuthContext,
        source_name: str,
        source_type: str,
        content: str,
        allowed_roles: List[str],
        chunk_size: int = 800,
    ) -> Dict[str, Any]:
        # CRITICAL: Redact ALL PII BEFORE chunking or embedding!
        redacted = self.state.pii.redact_text(content)
        clean_text = redacted.text
        chunks: List[Dict[str, Any]] = []

        for idx in range(0, len(clean_text), chunk_size):
            piece = clean_text[idx : idx + chunk_size].strip()
            if not piece:
                continue
            chunks.append({
                "id": self.state.new_id(),
                "org_id": ctx.org_id,
                "workspace_id": ctx.workspace_id,
                "source_name": source_name,
                "source_type": source_type,
                "content_redacted": piece,
                "allowed_roles": list(allowed_roles),
                "pii_redacted": True,
            })

        with self.state.lock:
            self.state.rag_chunks.setdefault(ctx.org_id, []).extend(chunks)

        self.state.append_audit(
            org_id=ctx.org_id,
            user_id=ctx.user_id,
            action="rag_document_ingested",
            pii_blocked=redacted.had_pii,
        )
        return {
            "source_name": source_name,
            "chunks_indexed": len(chunks),
            "pii_entities_redacted": redacted.redacted_count,
            "entity_counts": redacted.entity_counts,
        }

    def search(self, ctx: AuthContext, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """Hard pre-filter on org_id, workspace_id, AND user role BEFORE scoring."""
        q_tokens = _tokenize(query)
        candidates = [
            c
            for c in self.state.rag_chunks.get(ctx.org_id, [])
            if c["workspace_id"] == ctx.workspace_id and ctx.role in c["allowed_roles"]
        ]
        scored = []
        for c in candidates:
            c_tokens = _tokenize(c["content_redacted"])
            overlap = len(q_tokens & c_tokens)
            if overlap > 0:
                score = round(overlap / max(1, len(q_tokens)), 4)
                scored.append((score, c))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {
                "id": c["id"],
                "source_name": c["source_name"],
                "source_type": c["source_type"],
                "score": score,
                "content_redacted": c["content_redacted"],
            }
            for score, c in scored[:top_k]
        ]
