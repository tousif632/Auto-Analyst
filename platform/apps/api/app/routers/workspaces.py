"""Workspace, RBAC Team, Privacy Mode, BYO-LLM Vault & Immutable Audit Log Router."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security_deps import AuthContext, get_current_auth, require_roles
from app.core.state import AppState, get_state
from app.schemas.api_schemas import LLMConfigRequest, PrivacyModeUpdateRequest, TeamInviteRequest

router = APIRouter(prefix="/workspace", tags=["Workspace & Security"])


@router.patch("/privacy-mode")
def set_privacy_mode(
    payload: PrivacyModeUpdateRequest,
    ctx: AuthContext = Depends(require_roles({"owner", "admin"})),
    state: AppState = Depends(get_state),
) -> dict:
    ws = state.workspaces[ctx.workspace_id]
    ws["privacy_mode"] = payload.privacy_mode
    state.append_audit(
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        action="privacy_mode_updated",
        privacy_mode=payload.privacy_mode,
    )
    return {"ok": True, "privacy_mode": payload.privacy_mode}


@router.get("/team")
def list_team(ctx: AuthContext = Depends(get_current_auth), state: AppState = Depends(get_state)) -> dict:
    return {"members": state.memberships.get(ctx.org_id, [])}


@router.post("/team/invite", status_code=status.HTTP_201_CREATED)
def invite_member(
    payload: TeamInviteRequest,
    ctx: AuthContext = Depends(require_roles({"owner", "admin"})),
    state: AppState = Depends(get_state),
) -> dict:
    lic = state.org_licenses.get(ctx.org_id, {"max_seats": 1})
    members = state.memberships.setdefault(ctx.org_id, [])
    if len(members) >= int(lic["max_seats"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Seat limit reached ({lic['max_seats']}). Upgrade license in Billing.",
        )
    entry = {"user_id": None, "email": payload.email.strip().lower(), "role": payload.role, "status": "invited"}
    members.append(entry)
    state.append_audit(org_id=ctx.org_id, user_id=ctx.user_id, action="team_member_invited")
    return {"ok": True, "member": entry}


@router.put("/llm-config")
def save_llm_config(
    payload: LLMConfigRequest,
    ctx: AuthContext = Depends(require_roles({"owner", "admin", "billing"})),
    state: AppState = Depends(get_state),
) -> dict:
    api_key_enc = None
    if payload.mode == "byo_key":
        if not payload.api_key or len(payload.api_key.strip()) < 8:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Valid API key required for BYO-LLM mode.")
        # Envelope-encrypted with AES-256-GCM bound to workspace_id AAD!
        api_key_enc = state.cipher.encrypt(payload.api_key.strip(), aad=ctx.workspace_id)

    cfg = {
        "mode": payload.mode,
        "provider": payload.provider,
        "model_name": payload.model_name,
        "api_key_enc": api_key_enc,
        "base_url": payload.base_url,
    }
    state.llm_configs[ctx.workspace_id] = cfg
    state.append_audit(org_id=ctx.org_id, user_id=ctx.user_id, action="llm_config_updated", llm_mode=payload.mode)
    return {
        "ok": True,
        "mode": payload.mode,
        "provider": payload.provider,
        "model_name": payload.model_name,
        "has_encrypted_key": bool(api_key_enc),
    }


@router.get("/llm-config")
def get_llm_config(ctx: AuthContext = Depends(get_current_auth), state: AppState = Depends(get_state)) -> dict:
    cfg = state.llm_configs.get(ctx.workspace_id)
    if not cfg:
        return {
            "mode": "builtin",
            "provider": state.settings.default_llm_provider,
            "model_name": state.settings.default_llm_model,
            "has_encrypted_key": False,
        }
    return {
        "mode": cfg["mode"],
        "provider": cfg["provider"],
        "model_name": cfg["model_name"],
        "base_url": cfg.get("base_url"),
        "has_encrypted_key": bool(cfg.get("api_key_enc")),
    }


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = 50,
    ctx: AuthContext = Depends(require_roles({"owner", "admin"})),
    state: AppState = Depends(get_state),
) -> dict:
    items = state.audit_logs.get(ctx.org_id, [])[-max(1, min(limit, 200)) :]
    return {"logs": [vars(r) for r in reversed(items)]}


@router.delete("/data")
def erase_workspace_data(
    ctx: AuthContext = Depends(require_roles({"owner"})),
    state: AppState = Depends(get_state),
) -> dict:
    """DPDP / GDPR Right-to-Erasure: permanently wipe tenant OLAP data, RAG chunks, schemas & connections."""
    olap_deleted = state.olap_store.delete_tenant_data(ctx.org_id)
    with state.lock:
        state.orders_olap.pop(ctx.org_id, None)
        rag_count = len(state.rag_chunks.pop(ctx.org_id, []))
        conn_count = len(state.connections.pop(ctx.org_id, []))
        state.semantic_schemas.pop(ctx.org_id, None)
    state.append_audit(org_id=ctx.org_id, user_id=ctx.user_id, action="workspace_data_erased")
    return {"ok": True, "olap_wiped": olap_deleted, "rag_chunks_removed": rag_count, "connections_removed": conn_count}
