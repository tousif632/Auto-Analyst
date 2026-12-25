"""Application Runtime State — wires cryptography, billing ledger, and tenant-isolated stores.

Uses clean in-memory repositories in local dev/unit tests when DATABASE_URL is absent;
in production with PostgreSQL + pgvector + RLS, repository calls bind `SET LOCAL app.current_tenant_id`.
"""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from packages.billing_core import (
    AtomicWalletLedger,
    LicenseService,
    RazorpayAdapter,
    StripeAdapter,
)
from packages.connector_sdk import TenantOLAPStore, UnifiedOrder
from packages.query_firewall import PrivacyPolicyEngine
from packages.security import EnvelopeCipher, LocalMasterKeyAdapter, PIIRedactor, TokenService
from packages.security.jwt_tokens import generate_ed25519_keypair_b64
from .config import Settings, get_settings


@dataclass
class AuditRecord:
    id: str
    org_id: str
    user_id: Optional[str]
    action: str
    privacy_mode: str
    query_hash: str
    tables_accessed: List[str]
    pii_blocked: bool
    llm_mode: str
    tokens_used: int
    duration_ms: int
    created_at: float = field(default_factory=time.time)


class AppState:
    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self.lock = threading.Lock()

        # Cryptography (Ed25519 JWTs + License signing + AES-256-GCM Envelope Encryption)
        jwt_priv, jwt_pub = self.settings.jwt_private_key_b64, self.settings.jwt_public_key_b64
        if not jwt_priv or not jwt_pub:
            if self.settings.app_env == "production":
                raise RuntimeError("JWT_PRIVATE_KEY_B64 and JWT_PUBLIC_KEY_B64 must be set in production.")
            jwt_priv, jwt_pub = generate_ed25519_keypair_b64()

        lic_priv, lic_pub = self.settings.license_private_key_b64, self.settings.license_public_key_b64
        if not lic_priv or not lic_pub:
            lic_priv, lic_pub = jwt_priv, jwt_pub

        self.tokens = TokenService(private_key_b64=jwt_priv, public_key_b64=jwt_pub)
        self.licenses = LicenseService(private_key_b64=lic_priv, public_key_b64=lic_pub)
        self.cipher = EnvelopeCipher(LocalMasterKeyAdapter(self.settings.master_kek_hex))
        self.pii = PIIRedactor()
        self.privacy = PrivacyPolicyEngine()

        # Monetization
        self.wallet = AtomicWalletLedger()
        self.razorpay = RazorpayAdapter(
            key_id=self.settings.razorpay_key_id,
            key_secret=self.settings.razorpay_key_secret,
            webhook_secret=self.settings.razorpay_webhook_secret,
        )
        self.stripe = StripeAdapter(
            secret_key=self.settings.stripe_secret_key,
            webhook_secret=self.settings.stripe_webhook_secret,
        )

        # Tenant-isolated control & OLAP stores (swapped to Postgres/DuckDB/pgvector in prod)
        self.users_by_email: Dict[str, Dict[str, Any]] = {}
        self.users_by_id: Dict[str, Dict[str, Any]] = {}
        self.sessions_by_hash: Dict[str, Dict[str, Any]] = {}
        self.orgs: Dict[str, Dict[str, Any]] = {}
        self.memberships: Dict[str, List[Dict[str, Any]]] = {}  # org_id -> list of {user_id, email, role}
        self.workspaces: Dict[str, Dict[str, Any]] = {}
        self.org_licenses: Dict[str, Dict[str, Any]] = {}
        self.payments: Dict[str, Dict[str, Any]] = {}
        self.webhook_events: set[str] = set()
        self.llm_configs: Dict[str, Dict[str, Any]] = {}  # workspace_id -> config (encrypted key)
        self.connections: Dict[str, List[Dict[str, Any]]] = {}  # org_id -> connections
        self.semantic_schemas: Dict[str, Dict[str, List[Dict[str, str]]]] = {}  # org_id -> table -> cols
        self.olap_store = TenantOLAPStore(base_dir=self.settings.app_env == "test" and "data/olap_test" or "data/olap")
        self.orders_olap: Dict[str, List[UnifiedOrder]] = {}  # in-memory read cache backed by OLAP store
        self.metrics_requests_total: int = 0
        self.metrics_firewall_blocks_total: int = 0
        self.rag_chunks: Dict[str, List[Dict[str, Any]]] = {}  # org_id -> redacted chunks
        self.audit_logs: Dict[str, List[AuditRecord]] = {}  # org_id -> audit records
        self.automl_jobs: Dict[str, Dict[str, Any]] = {}  # job_id -> job status

    def new_id(self) -> str:
        return str(uuid.uuid4())

    def persist_orders(self, org_id: str, orders: List[UnifiedOrder]) -> None:
        with self.lock:
            self.olap_store.upsert_orders(org_id, orders)
            self.orders_olap[org_id] = self.olap_store.load_orders(org_id)

    def get_orders(self, org_id: str) -> List[UnifiedOrder]:
        if org_id not in self.orders_olap:
            self.orders_olap[org_id] = self.olap_store.load_orders(org_id)
        return self.orders_olap[org_id]

    def append_audit(
        self,
        org_id: str,
        user_id: Optional[str],
        action: str,
        privacy_mode: str = "aggregate_only",
        query_hash: str = "",
        tables_accessed: Optional[List[str]] = None,
        pii_blocked: bool = False,
        llm_mode: str = "none",
        tokens_used: int = 0,
        duration_ms: int = 0,
    ) -> None:
        rec = AuditRecord(
            id=self.new_id(),
            org_id=org_id,
            user_id=user_id,
            action=action,
            privacy_mode=privacy_mode,
            query_hash=query_hash,
            tables_accessed=tables_accessed or [],
            pii_blocked=pii_blocked,
            llm_mode=llm_mode,
            tokens_used=tokens_used,
            duration_ms=duration_ms,
        )
        with self.lock:
            self.audit_logs.setdefault(org_id, []).append(rec)


_state_instance: Optional[AppState] = None


def get_state() -> AppState:
    global _state_instance
    if _state_instance is None:
        _state_instance = AppState()
    return _state_instance


def reset_state_for_tests() -> AppState:
    global _state_instance
    _state_instance = AppState()
    return _state_instance
