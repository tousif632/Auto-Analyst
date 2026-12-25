"""Ed25519 Offline & Cloud Software License JWT Issuer / Verifier."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from packages.security.jwt_tokens import TokenService
from .pricing import PLAN_CATALOG


@dataclass
class LicenseClaims:
    org_id: str
    plan_tier: str
    edition: str
    max_seats: int
    max_connections: int
    features: Dict[str, bool]
    exp: int


class LicenseService:
    """Issues and cryptographically verifies one-time software licenses (works offline!)."""

    def __init__(self, private_key_b64: Optional[str] = None, public_key_b64: Optional[str] = None) -> None:
        self._tokens = TokenService(
            private_key_b64=private_key_b64,
            public_key_b64=public_key_b64,
            issuer="auto-analyst-license",
        )

    def issue_license(
        self,
        org_id: str,
        plan_tier: str,
        edition: str = "cloud_saas",
        valid_days: int = 3650,  # ~10 years for one-time perpetual license
    ) -> str:
        if plan_tier not in PLAN_CATALOG:
            raise ValueError(f"Unknown plan_tier: {plan_tier}")
        plan = PLAN_CATALOG[plan_tier]
        claims = {
            "sub": org_id,
            "typ": "license",
            "tier": plan_tier,
            "edition": edition,
            "max_seats": plan["max_seats"],
            "max_connections": plan["max_connections"],
            "features": plan["features"],
        }
        return self._tokens.sign(claims, ttl_seconds=valid_days * 86400)

    def verify_license(self, license_jwt: str) -> LicenseClaims:
        payload = self._tokens.verify(license_jwt)
        if payload.get("typ") != "license":
            raise ValueError("Token is not a valid license JWT.")
        return LicenseClaims(
            org_id=str(payload["sub"]),
            plan_tier=str(payload["tier"]),
            edition=str(payload["edition"]),
            max_seats=int(payload["max_seats"]),
            max_connections=int(payload["max_connections"]),
            features=dict(payload.get("features", {})),
            exp=int(payload["exp"]),
        )
