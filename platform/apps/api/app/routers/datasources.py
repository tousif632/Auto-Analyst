"""Data Sources Router — CSV/Excel uploads (Amazon, Shopify, WooCommerce, POS), Read-Only SQL & Unified KPIs."""
from __future__ import annotations

import time
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from packages.connector_sdk import CommerceInsightEngine, ReadOnlySQLConnector, normalize_sales_csv
from app.core.security_deps import AuthContext, get_current_auth, require_roles
from app.core.state import AppState, get_state
from app.schemas.api_schemas import SQLConnectionRequest

router = APIRouter(prefix="/datasources", tags=["Data Sources & Unified Sales"])


@router.get("")
def list_connections(ctx: AuthContext = Depends(get_current_auth), state: AppState = Depends(get_state)) -> dict:
    # NEVER expose credentials_enc in API responses!
    safe = [
        {k: v for k, v in c.items() if k != "credentials_enc"}
        for c in state.connections.get(ctx.org_id, [])
    ]
    return {"connections": safe}


@router.post("/sql/connect", status_code=status.HTTP_201_CREATED)
def connect_sql_database(
    payload: SQLConnectionRequest,
    ctx: AuthContext = Depends(require_roles({"owner", "admin"})),
    state: AppState = Depends(get_state),
) -> dict:
    lic = state.org_licenses.get(ctx.org_id, {"max_connections": 2})
    conns = state.connections.setdefault(ctx.org_id, [])
    if len(conns) >= int(lic["max_connections"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Connection limit reached ({lic['max_connections']}). Upgrade license in Billing.",
        )

    connector = ReadOnlySQLConnector(
        db_type=payload.db_type,
        host=payload.host,
        port=payload.port,
        user=payload.user,
        password=payload.password,
        database=payload.database,
        ssl_mode=payload.ssl_mode,
    )
    check = connector.test_connection()
    if not check.ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Connection failed: {check.error_redacted}")

    schema_meta = connector.fetch_schema_metadata()
    connector.dispose()

    # Encrypt credentials with AES-256-GCM envelope encryption bound to org_id AAD
    creds_enc = state.cipher.encrypt_json(
        {
            "db_type": payload.db_type,
            "host": payload.host,
            "port": payload.port,
            "user": payload.user,
            "password": payload.password,
            "database": payload.database,
            "ssl_mode": payload.ssl_mode,
        },
        aad=ctx.org_id,
    )

    conn_id = state.new_id()
    record = {
        "id": conn_id,
        "name": payload.name,
        "connector_type": payload.db_type,
        "credentials_enc": creds_enc,
        "privacy_mode": payload.privacy_mode,
        "read_only_verified": check.read_only_verified,
        "tables_count": check.tables_count,
        "sync_status": "ok",
        "last_synced_at": time.time(),
        "warning": check.error_redacted,
    }
    conns.append(record)
    # Cache schema metadata ONLY (zero rows!)
    state.semantic_schemas.setdefault(ctx.org_id, {}).update(schema_meta)
    state.append_audit(
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        action="sql_connection_added",
        privacy_mode=payload.privacy_mode,
        tables_accessed=list(schema_meta.keys()),
    )
    return {k: v for k, v in record.items() if k != "credentials_enc"}


@router.post("/upload-csv", status_code=status.HTTP_201_CREATED)
async def upload_sales_csv(
    file: UploadFile = File(...),
    channel_override: Optional[str] = Form(default=None),
    ctx: AuthContext = Depends(require_roles({"owner", "admin", "analyst"})),
    state: AppState = Depends(get_state),
) -> dict:
    raw_bytes = await file.read()
    if len(raw_bytes) > 25 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="CSV exceeds 25MB limit.")
    try:
        csv_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV must be UTF-8 encoded.") from exc

    org = state.orgs[ctx.org_id]
    detected, orders = normalize_sales_csv(
        csv_text=csv_text,
        tenant_salt=ctx.org_id,
        channel_override=channel_override,
        currency=org["currency"],
    )
    if not orders:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No valid sales rows found in CSV.")

    state.persist_orders(ctx.org_id, orders)
    with state.lock:
        state.connections.setdefault(ctx.org_id, []).append({
            "id": state.new_id(),
            "name": file.filename or f"{detected}_upload.csv",
            "connector_type": "csv_upload",
            "detected_template": detected,
            "privacy_mode": state.workspaces[ctx.workspace_id]["privacy_mode"],
            "read_only_verified": True,
            "rows_ingested": len(orders),
            "sync_status": "ok",
            "last_synced_at": time.time(),
        })

    engine = CommerceInsightEngine()
    kpis = engine.compute_kpis(state.get_orders(ctx.org_id))
    suggestions = engine.generate_suggestions(kpis)
    state.append_audit(org_id=ctx.org_id, user_id=ctx.user_id, action="sales_csv_ingested", tables_accessed=["unified_orders"])
    return {
        "ok": True,
        "detected_template": detected,
        "rows_ingested": len(orders),
        "kpis": kpis,
        "suggestions": suggestions,
    }


@router.get("/dashboard/summary")
def get_dashboard_summary(ctx: AuthContext = Depends(get_current_auth), state: AppState = Depends(get_state)) -> dict:
    """Sub-200ms precomputed unified sales KPIs & business suggestions (zero live LLM call)."""
    orders = state.get_orders(ctx.org_id)
    engine = CommerceInsightEngine()
    kpis = engine.compute_kpis(orders)
    suggestions = engine.generate_suggestions(kpis)
    return {
        "currency": state.orgs[ctx.org_id]["currency"],
        "privacy_mode": state.workspaces[ctx.workspace_id]["privacy_mode"],
        "kpis": kpis,
        "suggestions": suggestions,
    }


@router.get("/schema-metadata")
def get_schema_metadata(ctx: AuthContext = Depends(get_current_auth), state: AppState = Depends(get_state)) -> dict:
    """Return sanitized schema metadata ONLY (zero rows, forbidden secret columns hidden)."""
    raw_schema = state.semantic_schemas.get(ctx.org_id, {})
    return {"schema": state.privacy.sanitize_schema_metadata(raw_schema)}
