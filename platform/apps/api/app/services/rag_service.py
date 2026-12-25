"""Tenant-Isolated Hybrid RAG Service — PII redaction BEFORE indexing + Vector/BM25 RRF fusion.

Uses:
1. Mandatory PII redaction BEFORE chunking & embedding.
2. Hard pre-filtering on `org_id`, `workspace_id`, and `allowed_roles` BEFORE scoring.
3. Hybrid scoring combining dense cosine similarity (normalized hashed n-gram vector locally,
   swappable to `pgvector` + `bge-m3`/cloud embeddings in prod) with keyword overlap via RRF.
"""
from __future__ import annotations

import hashlib
import math
import re
from typing import Any, Dict, List

from app.core.security_deps import AuthContext
from app.core.state import AppState

_VECTOR_DIM = 128


def _tokenize(text: str) -> List[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 2]


def embed_text_local(text: str, dim: int = _VECTOR_DIM) -> List[float]:
    """Deterministic L2-normalized feature-hashing dense embedding (handles word + char trigrams)."""
    vec = [0.0] * dim
    tokens = _tokenize(text)
    if not tokens:
        return vec
    features = list(tokens)
    for tok in tokens:
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                features.append(f"#{tok[i:i+3]}")
    for feat in features:
        h = int(hashlib.blake2b(feat.encode("utf-8"), digest_size=4).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cosine(a: List[float], b: List[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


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
                "embedding": embed_text_local(piece),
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
        """Hard pre-filter on org_id, workspace_id, AND role, then Hybrid BM25 + Cosine RRF."""
        q_tokens = set(_tokenize(query))
        q_vec = embed_text_local(query)

        candidates = [
            c
            for c in self.state.rag_chunks.get(ctx.org_id, [])
            if c["workspace_id"] == ctx.workspace_id and ctx.role in c["allowed_roles"]
        ]
        if not candidates:
            return []

        kw_scored = []
        vec_scored = []
        for c in candidates:
            c_tokens = set(_tokenize(c["content_redacted"]))
            kw_score = len(q_tokens & c_tokens) / max(1, len(q_tokens))
            v_score = _cosine(q_vec, c.get("embedding") or embed_text_local(c["content_redacted"]))
            kw_scored.append((kw_score, c))
            vec_scored.append((v_score, c))

        kw_scored.sort(key=lambda item: item[0], reverse=True)
        vec_scored.sort(key=lambda item: item[0], reverse=True)

        # Reciprocal Rank Fusion (RRF, k=60)
        rrf_k = 60.0
        rrf_map: Dict[str, float] = {}
        by_id: Dict[str, Dict[str, Any]] = {}
        for rank, (sc, c) in enumerate(kw_scored, start=1):
            cid = c["id"]
            by_id[cid] = c
            rrf_map[cid] = rrf_map.get(cid, 0.0) + (1.0 / (rrf_k + rank) if sc > 0 else 0.0)
        for rank, (sc, c) in enumerate(vec_scored, start=1):
            cid = c["id"]
            by_id[cid] = c
            rrf_map[cid] = rrf_map.get(cid, 0.0) + (1.0 / (rrf_k + rank) if sc > 0.05 else 0.0)

        ranked = sorted(rrf_map.items(), key=lambda kv: kv[1], reverse=True)
        hits = []
        for cid, score in ranked[:top_k]:
            if score <= 0:
                continue
            c = by_id[cid]
            hits.append({
                "id": c["id"],
                "source_name": c["source_name"],
                "source_type": c["source_type"],
                "score": round(score, 5),
                "search_mode": "hybrid_rrf",
                "content_redacted": c["content_redacted"],
            })
        return hits
