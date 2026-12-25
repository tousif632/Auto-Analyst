"""FastAPI Authentication, Tenant Isolation & RBAC Dependencies."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Set

from fastapi import Depends, HTTPException, Header, status

from .state import AppState, get_state


@dataclass
class AuthContext:
    user_id: str
    email: str
    org_id: str
    workspace_id: str
    role: str


def get_current_auth(
    authorization: str = Header(default=""),
    state: AppState = Depends(get_state),
) -> AuthContext:
    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer access token.",
        )
    token = authorization[7:].strip()
    try:
        claims = state.tokens.verify(token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    if claims.get("typ") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type.")

    user = state.users_by_id.get(claims["sub"])
    if not user or not user.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account inactive or not found.")

    return AuthContext(
        user_id=str(claims["sub"]),
        email=str(claims["email"]),
        org_id=str(claims["org_id"]),
        workspace_id=str(claims["workspace_id"]),
        role=str(claims["role"]),
    )


def require_roles(allowed_roles: Set[str]) -> Callable[..., AuthContext]:
    def _checker(ctx: AuthContext = Depends(get_current_auth)) -> AuthContext:
        if ctx.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{ctx.role}' lacks permission. Required one of: {sorted(allowed_roles)}.",
            )
        return ctx

    return _checker
