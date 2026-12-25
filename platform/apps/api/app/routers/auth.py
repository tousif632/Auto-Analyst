"""Auth Router — Signup, Login, Rotating Refresh Cookies, Logout, Profile & Active Sessions."""
from __future__ import annotations

import re
import time

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response, status

from packages.security import (
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from packages.security.totp import build_otpauth_uri, generate_totp_secret, verify_totp_code
from app.core.security_deps import AuthContext, get_current_auth
from app.core.state import AppState, get_state
from app.schemas.api_schemas import (
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    TOTPVerifyRequest,
    TokenResponse,
)

router = APIRouter(prefix="/auth", tags=["Auth & Profile"])


def _check_csrf_origin(origin: str, state: AppState) -> None:
    """Reject cross-site cookie refresh/logout requests from untrusted origins."""
    if origin and state.settings.cors_origins and origin not in state.settings.cors_origins:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Untrusted request origin.")


def _issue_session_tokens(
    response: Response,
    state: AppState,
    user: dict,
    org_id: str,
    workspace_id: str,
    role: str,
    device_name: str = "Web Browser",
    family_id: str | None = None,
) -> TokenResponse:
    access_token = state.tokens.sign(
        {
            "sub": user["id"],
            "email": user["email"],
            "org_id": org_id,
            "workspace_id": workspace_id,
            "role": role,
            "typ": "access",
        },
        ttl_seconds=state.settings.jwt_access_ttl_seconds,
    )
    raw_refresh = generate_refresh_token()
    r_hash = hash_refresh_token(raw_refresh)
    fam = family_id or state.new_id()
    now = time.time()
    ttl_days = state.settings.jwt_refresh_ttl_days

    state.sessions_by_hash[r_hash] = {
        "id": state.new_id(),
        "user_id": user["id"],
        "org_id": org_id,
        "workspace_id": workspace_id,
        "role": role,
        "family_id": fam,
        "device_name": device_name,
        "revoked_at": None,
        "expires_at": now + (ttl_days * 86400),
        "created_at": now,
    }

    response.set_cookie(
        key="aa_refresh_token",
        value=raw_refresh,
        httponly=True,
        secure=state.settings.cookie_secure,
        samesite=state.settings.cookie_samesite,
        max_age=ttl_days * 86400,
        path="/v1/auth",
    )

    org = state.orgs[org_id]
    ws = state.workspaces[workspace_id]
    return TokenResponse(
        access_token=access_token,
        expires_in=state.settings.jwt_access_ttl_seconds,
        user={"id": user["id"], "email": user["email"], "full_name": user["full_name"], "timezone": user["timezone"]},
        org={"id": org["id"], "name": org["name"], "slug": org["slug"], "currency": org["currency"], "country": org["country"]},
        workspace={"id": ws["id"], "name": ws["name"], "privacy_mode": ws["privacy_mode"]},
        role=role,
    )


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, response: Response, state: AppState = Depends(get_state)) -> TokenResponse:
    email_norm = payload.email.strip().lower()
    if email_norm in state.users_by_email:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    user_id = state.new_id()
    org_id = state.new_id()
    ws_id = state.new_id()
    slug_base = re.sub(r"[^a-z0-9]+", "-", payload.org_name.lower()).strip("-") or "org"
    slug = f"{slug_base}-{org_id[:6]}"

    user = {
        "id": user_id,
        "email": email_norm,
        "password_hash": hash_password(payload.password),
        "full_name": payload.full_name.strip(),
        "phone": None,
        "timezone": "Asia/Kolkata" if payload.country.upper() == "IN" else "UTC",
        "preferred_lang": "en",
        "mfa_enabled": False,
        "is_active": True,
        "created_at": time.time(),
    }
    org = {
        "id": org_id,
        "name": payload.org_name.strip(),
        "slug": slug,
        "country": payload.country.upper(),
        "currency": payload.currency.upper(),
        "default_privacy_mode": "aggregate_only",
        "automl_enabled": True,
    }
    ws = {
        "id": ws_id,
        "org_id": org_id,
        "name": "Main Business Workspace",
        "privacy_mode": "aggregate_only",
    }

    with state.lock:
        state.users_by_email[email_norm] = user
        state.users_by_id[user_id] = user
        state.orgs[org_id] = org
        state.workspaces[ws_id] = ws
        state.memberships[org_id] = [{"user_id": user_id, "email": email_norm, "role": "owner", "status": "active"}]
        # Provision trial license + $2.00 welcome AI credit
        trial_jwt = state.licenses.issue_license(org_id=org_id, plan_tier="starter", edition="cloud_saas", valid_days=14)
        state.org_licenses[org_id] = {
            "plan_tier": "trial",
            "edition": "cloud_saas",
            "status": "active",
            "max_seats": 2,
            "max_connections": 2,
            "signed_license_jwt": trial_jwt,
        }
        state.wallet.topup(org_id, 2_000_000, f"welcome_credit:{org_id}")

    state.append_audit(org_id=org_id, user_id=user_id, action="org_signup")
    return _issue_session_tokens(response, state, user, org_id, ws_id, "owner")


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, response: Response, state: AppState = Depends(get_state)) -> TokenResponse:
    email_norm = payload.email.strip().lower()
    user = state.users_by_email.get(email_norm)
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    # Resolve primary org membership
    org_id, role = None, "viewer"
    for oid, members in state.memberships.items():
        for m in members:
            if m["user_id"] == user["id"] and m["status"] == "active":
                org_id = oid
                role = m["role"]
                break
        if org_id:
            break
    if not org_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No active organization membership found.")

    ws_id = next(wid for wid, w in state.workspaces.items() if w["org_id"] == org_id)
    state.append_audit(org_id=org_id, user_id=user["id"], action="user_login")
    return _issue_session_tokens(response, state, user, org_id, ws_id, role, device_name=payload.device_name)


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(
    response: Response,
    origin: str = Header(default=""),
    aa_refresh_token: str = Cookie(default=""),
    state: AppState = Depends(get_state),
) -> TokenResponse:
    _check_csrf_origin(origin, state)
    if not aa_refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh cookie.")
    r_hash = hash_refresh_token(aa_refresh_token)
    sess = state.sessions_by_hash.get(r_hash)
    if not sess:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    # Reuse detection: if an already-revoked refresh token is replayed, revoke entire family!
    if sess["revoked_at"] is not None:
        fam = sess["family_id"]
        for s in state.sessions_by_hash.values():
            if s["family_id"] == fam:
                s["revoked_at"] = time.time()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token reuse detected. Session family revoked.")

    if sess["expires_at"] < time.time():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired.")

    sess["revoked_at"] = time.time()
    user = state.users_by_id[sess["user_id"]]
    return _issue_session_tokens(
        response,
        state,
        user,
        sess["org_id"],
        sess["workspace_id"],
        sess["role"],
        device_name=sess["device_name"],
        family_id=sess["family_id"],
    )


@router.post("/logout")
def logout(
    response: Response,
    origin: str = Header(default=""),
    aa_refresh_token: str = Cookie(default=""),
    state: AppState = Depends(get_state),
) -> dict:
    _check_csrf_origin(origin, state)
    if aa_refresh_token:
        sess = state.sessions_by_hash.get(hash_refresh_token(aa_refresh_token))
        if sess:
            sess["revoked_at"] = time.time()
    response.delete_cookie("aa_refresh_token", path="/v1/auth")
    return {"ok": True}


@router.get("/me")
def get_profile(ctx: AuthContext = Depends(get_current_auth), state: AppState = Depends(get_state)) -> dict:
    user = state.users_by_id[ctx.user_id]
    org = state.orgs[ctx.org_id]
    ws = state.workspaces[ctx.workspace_id]
    return {
        "user": {
            "id": user["id"],
            "email": user["email"],
            "full_name": user["full_name"],
            "phone": user["phone"],
            "timezone": user["timezone"],
            "preferred_lang": user["preferred_lang"],
            "mfa_enabled": user["mfa_enabled"],
        },
        "org": org,
        "workspace": ws,
        "role": ctx.role,
    }


@router.patch("/me")
def update_profile(
    payload: ProfileUpdateRequest,
    ctx: AuthContext = Depends(get_current_auth),
    state: AppState = Depends(get_state),
) -> dict:
    user = state.users_by_id[ctx.user_id]
    if payload.full_name is not None:
        user["full_name"] = payload.full_name.strip()
    if payload.phone is not None:
        user["phone"] = payload.phone.strip()
    if payload.timezone is not None:
        user["timezone"] = payload.timezone.strip()
    if payload.preferred_lang is not None:
        user["preferred_lang"] = payload.preferred_lang.strip()
    return {"ok": True, "user": {k: user[k] for k in ("id", "email", "full_name", "phone", "timezone", "preferred_lang")}}


@router.get("/sessions")
def list_sessions(ctx: AuthContext = Depends(get_current_auth), state: AppState = Depends(get_state)) -> dict:
    active = [
        {"id": s["id"], "device_name": s["device_name"], "created_at": s["created_at"], "expires_at": s["expires_at"]}
        for s in state.sessions_by_hash.values()
        if s["user_id"] == ctx.user_id and s["revoked_at"] is None
    ]
    return {"sessions": active}


@router.post("/mfa/enroll")
def mfa_enroll(ctx: AuthContext = Depends(get_current_auth), state: AppState = Depends(get_state)) -> dict:
    """Generate RFC 6238 TOTP secret, store envelope-encrypted, return otpauth URI for QR app."""
    user = state.users_by_id[ctx.user_id]
    secret = generate_totp_secret()
    user["mfa_secret_enc"] = state.cipher.encrypt(secret, aad=ctx.user_id)
    user["mfa_enabled"] = False
    return {
        "secret": secret,
        "otpauth_uri": build_otpauth_uri(secret, user["email"]),
        "note": "Scan with Google Authenticator / Authy, then verify with POST /v1/auth/mfa/verify.",
    }


@router.post("/mfa/verify")
def mfa_verify(
    payload: TOTPVerifyRequest,
    ctx: AuthContext = Depends(get_current_auth),
    state: AppState = Depends(get_state),
) -> dict:
    user = state.users_by_id[ctx.user_id]
    enc = user.get("mfa_secret_enc")
    if not enc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Run /mfa/enroll first.")
    secret = state.cipher.decrypt(enc, aad=ctx.user_id)
    if not verify_totp_code(secret, payload.code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid 6-digit TOTP code.")
    user["mfa_enabled"] = True
    state.append_audit(org_id=ctx.org_id, user_id=ctx.user_id, action="mfa_enabled")
    return {"ok": True, "mfa_enabled": True}
