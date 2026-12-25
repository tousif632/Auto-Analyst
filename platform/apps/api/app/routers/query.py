"""Zero-Trust Ask AI (Query Broker + SSE Streaming) & Tenant-Isolated RAG Router."""
from __future__ import annotations

import json
from typing import AsyncGenerator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.core.security_deps import AuthContext, get_current_auth, require_roles
from app.core.state import AppState, get_state
from app.schemas.api_schemas import AskAIRequest, RAGIngestRequest, RAGSearchRequest
from app.services.query_broker import ZeroTrustQueryBroker
from app.services.rag_service import TenantRAGService

router = APIRouter(prefix="/ai", tags=["Zero-Trust Ask AI & RAG"])


@router.post("/ask")
async def ask_ai(
    payload: AskAIRequest,
    ctx: AuthContext = Depends(require_roles({"owner", "admin", "analyst", "viewer"})),
    state: AppState = Depends(get_state),
) -> dict:
    broker = ZeroTrustQueryBroker(state)
    return await broker.execute_question(
        ctx=ctx,
        question=payload.question,
        sql_draft=payload.sql_draft,
        semantic_query=payload.semantic_query,
        connection_id=payload.connection_id,
        privacy_mode_override=payload.privacy_mode_override,
    )


@router.post("/ask/stream")
async def ask_ai_stream(
    payload: AskAIRequest,
    ctx: AuthContext = Depends(require_roles({"owner", "admin", "analyst", "viewer"})),
    state: AppState = Depends(get_state),
) -> StreamingResponse:
    """Server-Sent Events stream for instant zero-lag perceived response."""
    broker = ZeroTrustQueryBroker(state)

    async def _gen() -> AsyncGenerator[str, None]:
        yield f"data: {json.dumps({'stage': 'validating', 'msg': 'Checking RBAC & Zero-Trust Firewall...'})}\n\n"
        result = await broker.execute_question(
            ctx=ctx,
            question=payload.question,
            sql_draft=payload.sql_draft,
            semantic_query=payload.semantic_query,
            privacy_mode_override=payload.privacy_mode_override,
        )
        yield f"data: {json.dumps({'stage': 'result', 'payload': result})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.post("/rag/ingest")
def rag_ingest(
    payload: RAGIngestRequest,
    ctx: AuthContext = Depends(require_roles({"owner", "admin", "analyst"})),
    state: AppState = Depends(get_state),
) -> dict:
    rag = TenantRAGService(state)
    return rag.ingest_document(
        ctx=ctx,
        source_name=payload.source_name,
        source_type=payload.source_type,
        content=payload.content,
        allowed_roles=payload.allowed_roles,
    )


@router.post("/rag/search")
def rag_search(
    payload: RAGSearchRequest,
    ctx: AuthContext = Depends(get_current_auth),
    state: AppState = Depends(get_state),
) -> dict:
    rag = TenantRAGService(state)
    hits = rag.search(ctx=ctx, query=payload.query, top_k=payload.top_k)
    return {"hits": hits, "tenant_isolated": True, "pii_redacted": True}
