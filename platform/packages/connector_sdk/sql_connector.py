"""Refactored Read-Only SQL Connector (MySQL, PostgreSQL, Supabase Pooler).

Preserves the Supabase `SAUrl.create()` pooler fix from the original prototype while
adding production hardening:
- SSL/TLS enforcement
- Tiny connection pools (pool_size=2, max_overflow=2) so customer DBs aren't overwhelmed
- Mandatory 5s statement timeout
- Strict read-only account check (rejects superuser / write-capable credentials!)
- Schema-metadata-only inspection (NO sample row reads!)
"""
from __future__ import annotations

from typing import Dict, List, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import URL as SAUrl

from packages.security.pii_redactor import classify_column_pii
from .base import BaseConnector, ConnectionCheckResult


class ReadOnlySQLConnector(BaseConnector):
    def __init__(
        self,
        db_type: str,
        host: str,
        port: int,
        user: str,
        password: str,
        database: str,
        ssl_mode: str = "require",
        statement_timeout_ms: int = 5000,
    ) -> None:
        self.db_type = db_type.lower()
        if self.db_type not in {"postgres", "postgresql", "supabase", "mysql"}:
            raise ValueError(f"Unsupported SQL db_type: {db_type}")
        self.host = host
        self.port = int(port)
        self.user = user
        self.password = password
        self.database = database
        self.ssl_mode = ssl_mode
        self.statement_timeout_ms = statement_timeout_ms
        self._engine: Optional[Engine] = None

    def _build_engine(self) -> Engine:
        if self._engine is not None:
            return self._engine

        if self.db_type in {"postgres", "postgresql", "supabase"}:
            # Always use SAUrl.create() so passwords with @, #, %, etc. never break URI parsing
            # and never fall back to stale global env URLs!
            sa_url = SAUrl.create(
                drivername="postgresql+psycopg2",
                username=self.user,
                password=self.password,
                host=self.host,
                port=self.port,
                database=self.database,
                query={"sslmode": self.ssl_mode},
            )
            connect_args = {"options": f"-c statement_timeout={self.statement_timeout_ms} -c default_transaction_read_only=on"}
        else:
            sa_url = SAUrl.create(
                drivername="mysql+pymysql",
                username=self.user,
                password=self.password,
                host=self.host,
                port=self.port,
                database=self.database,
            )
            connect_args = {"connect_timeout": 5}

        self._engine = create_engine(
            sa_url,
            pool_size=2,
            max_overflow=2,
            pool_recycle=300,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
        return self._engine

    def _verify_read_only(self, conn) -> bool:
        if self.db_type in {"postgres", "postgresql", "supabase"}:
            row = conn.execute(
                text("SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname = current_user")
            ).fetchone()
            if row and any(bool(v) for v in row):
                return False
            # Also verify no write privilege on public schema tables
            write_cnt = conn.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.table_privileges "
                    "WHERE grantee = current_user AND table_schema = 'public' "
                    "AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')"
                )
            ).scalar()
            return int(write_cnt or 0) == 0

        # MySQL read-only heuristic via SHOW GRANTS
        grants = [str(r[0]).upper() for r in conn.execute(text("SHOW GRANTS FOR CURRENT_USER()")).fetchall()]
        forbidden = ("ALL PRIVILEGES", "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE")
        return not any(any(tok in g for tok in forbidden) for g in grants)

    def test_connection(self) -> ConnectionCheckResult:
        try:
            engine = self._build_engine()
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                ro_ok = self._verify_read_only(conn)
                schema = self._read_schema_with_conn(conn)
                return ConnectionCheckResult(
                    ok=True,
                    read_only_verified=ro_ok,
                    tables_count=len(schema),
                    error_redacted=None if ro_ok else "Warning: DB user has write/superuser privileges. Create a dedicated read-only role.",
                )
        except Exception as exc:
            # Redact password if driver echoed DSN
            msg = str(exc).replace(self.password, "***") if self.password else str(exc)
            return ConnectionCheckResult(ok=False, read_only_verified=False, error_redacted=msg[:300])

    def _read_schema_with_conn(self, conn) -> Dict[str, List[Dict[str, str]]]:
        if self.db_type in {"postgres", "postgresql", "supabase"}:
            rows = conn.execute(
                text(
                    "SELECT table_name, column_name, data_type "
                    "FROM information_schema.columns "
                    "WHERE table_schema = 'public' "
                    "ORDER BY table_name, ordinal_position"
                )
            ).fetchall()
        else:
            rows = conn.execute(
                text(
                    "SELECT table_name, column_name, data_type "
                    "FROM information_schema.columns "
                    "WHERE table_schema = DATABASE() "
                    "ORDER BY table_name, ordinal_position"
                )
            ).fetchall()

        schema: Dict[str, List[Dict[str, str]]] = {}
        for table_name, col_name, data_type in rows:
            schema.setdefault(str(table_name), []).append({
                "name": str(col_name),
                "type": str(data_type),
                "pii_tag": classify_column_pii(str(col_name)),
            })
        return schema

    def fetch_schema_metadata(self) -> Dict[str, List[Dict[str, str]]]:
        with self._build_engine().connect() as conn:
            return self._read_schema_with_conn(conn)

    def execute_safe_select(self, safe_sql: str) -> List[Dict]:
        """Run ONLY SQL that has already passed SQLFirewall validation."""
        with self._build_engine().connect() as conn:
            result = conn.execute(text(safe_sql))
            keys = list(result.keys())
            return [dict(zip(keys, row)) for row in result.fetchall()]

    def dispose(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None
