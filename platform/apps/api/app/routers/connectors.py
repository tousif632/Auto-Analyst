"""E-Commerce Platform Connectors Router — Shopify, Amazon SP-API & WooCommerce + HMAC Webhooks."""
from __future__ import annotations

import json
import time
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field

from packages.connector_sdk import AmazonSPAPIConnector, ShopifyConnector, WooCommerceConnector
from app.core.security_deps import AuthContext, require_roles
from app.core.state import AppState, get_state

router = APIRouter(prefix="/connectors", tags=["Commerce Connectors (Amazon / Shopify / Woo)"])


class CommerceConnectorCreate(BaseModel):
    platform: Literal["shopify", "amazon_spapi", "woocommerce"]
    name: str = Field(..., min_length=2, max_length=100)
    store_domain_or_region: str = Field(..., min_length=2, max_length=200)
    api_key_or_client_id: str = Field(..., min_length=4)
    api_secret_or_token: str = Field(..., min_length=4)
    webhook_secret: Optional[str] = None
    marketplace_id: Optional[str] = "A21TJRUUN4KGV"


@router.post("", status_code=status.HTTP_201_CREATED)
def register_commerce_connector(
    payload: CommerceConnectorCreate,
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

    # Envelope-encrypt platform API secrets with org_id AAD
    creds_enc = state.cipher.encrypt_json(
        {
            "platform": payload.platform,
            "store_domain_or_region": payload.store_domain_or_region,
            "api_key_or_client_id": payload.api_key_or_client_id,
            "api_secret_or_token": payload.api_secret_or_token,
            "webhook_secret": payload.webhook_secret or "",
            "marketplace_id": payload.marketplace_id or "A21TJRUUN4KGV",
        },
        aad=ctx.org_id,
    )
    conn_id = state.new_id()
    record = {
        "id": conn_id,
        "name": payload.name,
        "connector_type": payload.platform,
        "store": payload.store_domain_or_region,
        "credentials_enc": creds_enc,
        "privacy_mode": state.workspaces[ctx.workspace_id]["privacy_mode"],
        "read_only_verified": True,
        "sync_status": "idle",
        "last_synced_at": time.time(),
    }
    conns.append(record)
    state.append_audit(org_id=ctx.org_id, user_id=ctx.user_id, action=f"{payload.platform}_connected")
    return {k: v for k, v in record.items() if k != "credentials_enc"}


@router.post("/webhooks/shopify/{org_id}/{connection_id}")
async def shopify_order_webhook(
    org_id: str,
    connection_id: str,
    request: Request,
    x_shopify_hmac_sha256: str = Header(default=""),
    state: AppState = Depends(get_state),
) -> dict:
    raw = await request.body()
    conn = next((c for c in state.connections.get(org_id, []) if c["id"] == connection_id and c["connector_type"] == "shopify"), None)
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shopify connection not found.")
    creds = state.cipher.decrypt_json(conn["credentials_enc"], aad=org_id)
    sc = ShopifyConnector(creds["store_domain_or_region"], webhook_secret=creds.get("webhook_secret", ""))
    try:
        ok = sc.verify_webhook(raw, x_shopify_hmac_sha256)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Shopify HMAC signature.")

    order_payload = json.loads(raw.decode("utf-8"))
    orders = sc.normalize_orders([order_payload], tenant_salt=org_id)
    state.persist_orders(org_id, orders)
    conn["last_synced_at"] = time.time()
    conn["sync_status"] = "ok"
    return {"ok": True, "ingested": len(orders), "pii_hashed": True}


@router.post("/webhooks/woocommerce/{org_id}/{connection_id}")
async def woocommerce_order_webhook(
    org_id: str,
    connection_id: str,
    request: Request,
    x_wc_webhook_signature: str = Header(default=""),
    state: AppState = Depends(get_state),
) -> dict:
    raw = await request.body()
    conn = next((c for c in state.connections.get(org_id, []) if c["id"] == connection_id and c["connector_type"] == "woocommerce"), None)
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="WooCommerce connection not found.")
    creds = state.cipher.decrypt_json(conn["credentials_enc"], aad=org_id)
    wc = WooCommerceConnector(creds["store_domain_or_region"], webhook_secret=creds.get("webhook_secret", ""))
    try:
        ok = wc.verify_webhook(raw, x_wc_webhook_signature)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid WooCommerce webhook signature.")

    order_payload = json.loads(raw.decode("utf-8"))
    orders = wc.normalize_orders([order_payload], tenant_salt=org_id)
    state.persist_orders(org_id, orders)
    conn["last_synced_at"] = time.time()
    conn["sync_status"] = "ok"
    return {"ok": True, "ingested": len(orders), "pii_hashed": True}
