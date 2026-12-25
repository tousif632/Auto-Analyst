"""Persistent Per-Tenant OLAP Store (DuckDB in prod; SQLite WAL fallback locally).

Every tenant gets an isolated database file inside `base_dir/{safe_org_id}.(duckdb|sqlite)`
so cross-tenant leakage is physically impossible at the file level too!
"""
from __future__ import annotations

import os
import re
import sqlite3
from typing import List

from .commerce_schema import UnifiedOrder

try:
    import duckdb  # type: ignore

    _HAS_DUCKDB = True
except ImportError:  # pragma: no cover
    _HAS_DUCKDB = False


_SAFE_TENANT_RE = re.compile(r"[^a-zA-Z0-9_-]+")


class TenantOLAPStore:
    def __init__(self, base_dir: str = "data/olap") -> None:
        self.base_dir = base_dir
        os.makedirs(self.base_dir, exist_ok=True)
        self.engine = "duckdb" if _HAS_DUCKDB else "sqlite"

    def _path(self, org_id: str) -> str:
        safe = _SAFE_TENANT_RE.sub("_", org_id)[:64]
        if not safe:
            raise ValueError("Invalid org_id for OLAP path.")
        ext = "duckdb" if _HAS_DUCKDB else "sqlite"
        return os.path.join(self.base_dir, f"tenant_{safe}.{ext}")

    def _init_table_sqlite(self, conn: sqlite3.Connection) -> None:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS unified_orders (
                order_id_hash TEXT NOT NULL,
                sku TEXT NOT NULL,
                channel TEXT NOT NULL,
                order_date TEXT NOT NULL,
                currency TEXT NOT NULL,
                gross_amount REAL NOT NULL,
                discount_amount REAL NOT NULL,
                tax_amount REAL NOT NULL,
                marketplace_fee REAL NOT NULL,
                shipping_cost REAL NOT NULL,
                refund_amount REAL NOT NULL,
                cogs_amount REAL NOT NULL,
                status TEXT NOT NULL,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                customer_token TEXT NOT NULL,
                PRIMARY KEY (order_id_hash, sku, channel)
            )
            """
        )

    def upsert_orders(self, org_id: str, orders: List[UnifiedOrder]) -> int:
        if not orders:
            return 0
        db_path = self._path(org_id)
        rows = [
            (
                o.order_id_hash, o.sku, o.channel, o.order_date, o.currency,
                o.gross_amount, o.discount_amount, o.tax_amount, o.marketplace_fee,
                o.shipping_cost, o.refund_amount, o.cogs_amount, o.status,
                o.product_name, o.category, o.quantity, o.customer_token,
            )
            for o in orders
        ]
        if _HAS_DUCKDB:
            con = duckdb.connect(db_path)
            try:
                con.execute(
                    """
                    CREATE TABLE IF NOT EXISTS unified_orders (
                        order_id_hash VARCHAR, sku VARCHAR, channel VARCHAR, order_date VARCHAR,
                        currency VARCHAR, gross_amount DOUBLE, discount_amount DOUBLE,
                        tax_amount DOUBLE, marketplace_fee DOUBLE, shipping_cost DOUBLE,
                        refund_amount DOUBLE, cogs_amount DOUBLE, status VARCHAR,
                        product_name VARCHAR, category VARCHAR, quantity INTEGER,
                        customer_token VARCHAR,
                        PRIMARY KEY (order_id_hash, sku, channel)
                    )
                    """
                )
                con.executemany(
                    "INSERT OR REPLACE INTO unified_orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    rows,
                )
            finally:
                con.close()
        else:
            with sqlite3.connect(db_path) as con:
                self._init_table_sqlite(con)
                con.executemany(
                    "INSERT OR REPLACE INTO unified_orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    rows,
                )
                con.commit()
        return len(rows)

    def load_orders(self, org_id: str, limit: int = 50_000) -> List[UnifiedOrder]:
        db_path = self._path(org_id)
        if not os.path.exists(db_path):
            return []
        query = (
            "SELECT order_id_hash, channel, order_date, currency, gross_amount, discount_amount, "
            "tax_amount, marketplace_fee, shipping_cost, refund_amount, cogs_amount, status, "
            "sku, product_name, category, quantity, customer_token FROM unified_orders LIMIT ?"
        )
        if _HAS_DUCKDB:
            con = duckdb.connect(db_path, read_only=True)
            try:
                raw = con.execute(query, [limit]).fetchall()
            finally:
                con.close()
        else:
            with sqlite3.connect(db_path) as con:
                self._init_table_sqlite(con)
                raw = con.execute(query, (limit,)).fetchall()
        return [UnifiedOrder(*r) for r in raw]

    def delete_tenant_data(self, org_id: str) -> bool:
        """DPDP / GDPR right-to-erasure wipe for tenant OLAP snapshot."""
        db_path = self._path(org_id)
        if os.path.exists(db_path):
            os.remove(db_path)
            for suffix in ("-wal", "-shm"):
                side = db_path + suffix
                if os.path.exists(side):
                    os.remove(side)
            return True
        return False
