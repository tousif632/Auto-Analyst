"""Data Sources Router — CSV/Excel uploads (Amazon, Shopify, WooCommerce, POS), Read-Only SQL & Unified KPIs."""
from __future__ import annotations

import time
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from packages.connector_sdk import CommerceInsightEngine, ReadOnlySQLConnector, UnifiedOrder, normalize_sales_bytes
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
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="File exceeds 25MB limit.")
    org = state.orgs[ctx.org_id]
    try:
        detected, orders = normalize_sales_bytes(
            raw_bytes=raw_bytes,
            filename=file.filename or "sales.csv",
            tenant_salt=ctx.org_id,
            channel_override=channel_override,
            currency=org["currency"],
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not parse CSV/Excel file: {exc}") from exc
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


@router.post("/load-demo", status_code=status.HTTP_201_CREATED)
def load_demo_store(
    ctx: AuthContext = Depends(require_roles({"owner", "admin", "analyst"})),
    state: AppState = Depends(get_state),
) -> dict:
    """One-click realistic sample store (Amazon + Shopify + Offline POS) so new users see instant value."""
    cur = state.orgs[ctx.org_id]["currency"]
    demo_orders = [
        UnifiedOrder("demo_1", "amazon", "2026-12-19", cur, 3200, 150, 0, 520, 110, 0, 1450, "completed", "SKU-JKT", "Winter Jacket", "Apparel", 2, "c_demo_1"),
        UnifiedOrder("demo_2", "amazon", "2026-12-20", cur, 1600, 0, 0, 280, 90, 1600, 725, "refunded", "SKU-JKT", "Winter Jacket", "Apparel", 1, "c_demo_2"),
        UnifiedOrder("demo_3", "shopify", "2026-12-20", cur, 4800, 200, 0, 96, 120, 0, 2100, "completed", "SKU-SHOE", "Running Shoes", "Footwear", 2, "c_demo_3"),
        UnifiedOrder("demo_4", "shopify", "2026-12-21", cur, 2400, 0, 0, 48, 80, 0, 1050, "completed", "SKU-SHOE", "Running Shoes", "Footwear", 1, "c_demo_4"),
        UnifiedOrder("demo_5", "offline_pos", "2026-12-22", cur, 5500, 300, 0, 0, 0, 0, 2400, "completed", "SKU-BAG", "Leather Backpack", "Bags", 2, "c_demo_5"),
        UnifiedOrder("demo_6", "offline_pos", "2026-12-23", cur, 2750, 0, 0, 0, 0, 0, 1200, "completed", "SKU-BAG", "Leather Backpack", "Bags", 1, "c_demo_6"),
        UnifiedOrder("demo_7", "amazon", "2026-12-24", cur, 1900, 100, 0, 340, 90, 0, 920, "completed", "SKU-CAP", "Sports Cap Pack", "Accessories", 3, "c_demo_7"),
        UnifiedOrder("demo_8", "shopify", "2026-12-24", cur, 3600, 0, 0, 72, 100, 0, 1500, "completed", "SKU-WATCH", "Smart Band", "Electronics", 1, "c_demo_8"),
    ]
    state.persist_orders(ctx.org_id, demo_orders)
    engine = CommerceInsightEngine()
    kpis = engine.compute_kpis(state.get_orders(ctx.org_id))
    suggestions = engine.generate_suggestions(kpis)
    state.append_audit(org_id=ctx.org_id, user_id=ctx.user_id, action="demo_store_loaded", tables_accessed=["unified_orders"])
    return {"ok": True, "rows_loaded": len(demo_orders), "kpis": kpis, "suggestions": suggestions}
