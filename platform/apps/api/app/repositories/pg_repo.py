"""PostgreSQL + RLS Async Repository Layer.

Executes every tenant-scoped query inside `tenant_session(org_id)` so PostgreSQL
Row-Level Security (`app.current_tenant_id`) enforces isolation at the DB engine level.
"""
from __future__ import annotations

import uuid
from typing import List, Optional

from sqlalchemy import select

from app.core.database import tenant_session
from app.models.control_plane import (
    AuditLogRecord,
    DataConnectionRecord,
    LicenseRecord,
    Organization,
    TokenLedgerRecord,
    WalletAccount,
)


class PostgresControlPlaneRepo:
    async def get_organization(self, org_id: str) -> Optional[Organization]:
        async with tenant_session(org_id) as session:
            return await session.get(Organization, uuid.UUID(org_id))

    async def get_license(self, org_id: str) -> Optional[LicenseRecord]:
        async with tenant_session(org_id) as session:
            res = await session.execute(select(LicenseRecord).where(LicenseRecord.org_id == uuid.UUID(org_id)))
            return res.scalar_one_or_none()

    async def list_connections(self, org_id: str) -> List[DataConnectionRecord]:
        async with tenant_session(org_id) as session:
            res = await session.execute(select(DataConnectionRecord))
            return list(res.scalars().all())

    async def list_audit_logs(self, org_id: str, limit: int = 50) -> List[AuditLogRecord]:
        async with tenant_session(org_id) as session:
            res = await session.execute(select(AuditLogRecord).limit(limit))
            return list(res.scalars().all())

    async def atomic_reserve_credits(self, org_id: str, max_cost_micro_usd: int, idempotency_key: str) -> bool:
        """Row-locked (`FOR UPDATE`) atomic credit reservation inside Postgres RLS."""
        async with tenant_session(org_id) as session:
            res = await session.execute(
                select(WalletAccount).where(WalletAccount.org_id == uuid.UUID(org_id)).with_for_update()
            )
            wallet = res.scalar_one_or_none()
            if wallet is None:
                return False
            available = int(wallet.balance_micro_usd) - int(wallet.reserved_micro_usd)
            if available < max_cost_micro_usd:
                return False
            wallet.reserved_micro_usd = int(wallet.reserved_micro_usd) + max_cost_micro_usd
            session.add(
                TokenLedgerRecord(
                    org_id=uuid.UUID(org_id),
                    wallet_id=wallet.id,
                    entry_type="reserve",
                    amount_micro_usd=max_cost_micro_usd,
                    idempotency_key=idempotency_key,
                )
            )
            return True
