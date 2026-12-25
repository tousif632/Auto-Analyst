"""Double-entry Atomic Wallet Ledger (Reserve -> Settle / Refund).

Prevents concurrent requests from overdrafting prepaid token credits and
guarantees idempotent webhook top-ups.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class InsufficientCreditsError(RuntimeError):
    """Raised when available wallet balance (balance - reserved) is too low."""


@dataclass(frozen=True)
class LedgerEntry:
    entry_type: str  # topup | reserve | settle | refund
    org_id: str
    amount_micro_usd: int
    idempotency_key: str
    provider: Optional[str] = None
    model: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    created_at: float = field(default_factory=time.time)


class AtomicWalletLedger:
    """Thread-safe double-entry wallet ledger for unit testing & single-node/dev API.

    Production PostgreSQL deployments execute the identical Reserve -> Settle -> Refund
    contract inside `SELECT ... FOR UPDATE` transactions on `wallet_accounts` + `token_ledger`.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._balances: Dict[str, int] = {}
        self._reserved: Dict[str, int] = {}
        self._reservations: Dict[str, int] = {}  # idempotency_key -> reserved amount
        self._seen_keys: set[str] = set()
        self._entries: List[LedgerEntry] = []

    def get_wallet(self, org_id: str) -> Dict[str, int]:
        with self._lock:
            bal = self._balances.get(org_id, 0)
            res = self._reserved.get(org_id, 0)
            return {
                "balance_micro_usd": bal,
                "reserved_micro_usd": res,
                "available_micro_usd": bal - res,
            }

    def topup(self, org_id: str, amount_micro_usd: int, idempotency_key: str) -> bool:
        """Credit wallet idempotently. Returns False if idempotency_key was already processed."""
        if amount_micro_usd <= 0:
            raise ValueError("Top-up amount must be positive.")
        with self._lock:
            if idempotency_key in self._seen_keys:
                return False
            self._seen_keys.add(idempotency_key)
            self._balances[org_id] = self._balances.get(org_id, 0) + amount_micro_usd
            self._entries.append(LedgerEntry("topup", org_id, amount_micro_usd, idempotency_key))
            return True

    def reserve(self, org_id: str, max_cost_micro_usd: int, reservation_key: str) -> None:
        if max_cost_micro_usd < 0:
            raise ValueError("Reservation amount cannot be negative.")
        with self._lock:
            if reservation_key in self._reservations:
                return  # Idempotent retry
            bal = self._balances.get(org_id, 0)
            res = self._reserved.get(org_id, 0)
            available = bal - res
            if available < max_cost_micro_usd:
                raise InsufficientCreditsError(
                    f"Insufficient credits: available={available}, required={max_cost_micro_usd}"
                )
            self._reserved[org_id] = res + max_cost_micro_usd
            self._reservations[reservation_key] = max_cost_micro_usd
            self._entries.append(LedgerEntry("reserve", org_id, max_cost_micro_usd, reservation_key))

    def settle(
        self,
        org_id: str,
        reservation_key: str,
        actual_cost_micro_usd: int,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
    ) -> int:
        """Release reservation and deduct exact billed cost. Never charges above reserve + balance."""
        settle_key = f"settle:{reservation_key}"
        with self._lock:
            if settle_key in self._seen_keys:
                return 0
            reserved_amt = self._reservations.pop(reservation_key, 0)
            self._reserved[org_id] = max(0, self._reserved.get(org_id, 0) - reserved_amt)
            bal = self._balances.get(org_id, 0)
            charge = max(0, min(actual_cost_micro_usd, bal))
            self._balances[org_id] = bal - charge
            self._seen_keys.add(settle_key)
            self._entries.append(
                LedgerEntry(
                    entry_type="settle",
                    org_id=org_id,
                    amount_micro_usd=-charge,
                    idempotency_key=settle_key,
                    provider=provider,
                    model=model,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                )
            )
            return charge

    def refund(self, org_id: str, reservation_key: str) -> int:
        """Cancel a reservation when an upstream LLM call fails (user pays 0)."""
        refund_key = f"refund:{reservation_key}"
        with self._lock:
            if refund_key in self._seen_keys:
                return 0
            reserved_amt = self._reservations.pop(reservation_key, 0)
            self._reserved[org_id] = max(0, self._reserved.get(org_id, 0) - reserved_amt)
            self._seen_keys.add(refund_key)
            self._entries.append(LedgerEntry("refund", org_id, reserved_amt, refund_key))
            return reserved_amt

    def list_entries(self, org_id: str, limit: int = 50) -> List[LedgerEntry]:
        with self._lock:
            items = [e for e in self._entries if e.org_id == org_id]
            return list(reversed(items[-limit:]))
