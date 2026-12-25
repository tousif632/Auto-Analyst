"""SQL AST Firewall — Blocks DML/DDL, injection, system tables, PII columns, and unbounded queries.

Uses `sqlglot` when installed for full multi-dialect AST verification, AND applies
strict deterministic lexical + structural checks so zero unsafe SQL passes even in
minimal environments.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from packages.security.pii_redactor import classify_column_pii

try:
    import sqlglot  # type: ignore
    from sqlglot import exp  # type: ignore

    _HAS_SQLGLOT = True
except ImportError:  # pragma: no cover
    _HAS_SQLGLOT = False


class SQLFirewallError(ValueError):
    """Raised when a generated or submitted SQL query violates zero-trust policy."""


@dataclass
class ValidationResult:
    safe_sql: str
    tables_accessed: List[str]
    pii_columns_blocked: List[str] = field(default_factory=list)
    enforced_limit: int = 100
    engine: str = "deterministic"


_FORBIDDEN_KEYWORDS = {
    "insert", "update", "delete", "drop", "alter", "create", "truncate", "grant",
    "revoke", "replace", "merge", "call", "exec", "execute", "copy", "attach",
    "detach", "pragma", "load", "unload", "vacuum", "reindex", "comment",
    "into", "outfile", "dumpfile", "listen", "notify", "set", "reset", "discard",
}

_FORBIDDEN_FUNCTIONS = {
    "pg_sleep", "pg_read_file", "pg_ls_dir", "pg_terminate_backend", "dblink",
    "dblink_exec", "lo_import", "lo_export", "sleep", "benchmark", "load_file",
    "xp_cmdshell", "system", "read_csv_auto", "read_parquet", "http_get",
}

_SYSTEM_SCHEMAS = {
    "pg_catalog", "information_schema", "mysql", "performance_schema", "sys",
    "sqlite_master", "sqlite_schema", "pg_shadow", "pg_authid", "pg_roles",
}

_COMMENT_RE = re.compile(r"(--[^\n]*|/\*[\s\S]*?\*/|#[^\n]*)")
_STRING_LIT_RE = re.compile(r"'(?:''|[^'])*'")
_IDENT_RE = re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\b")
_FROM_JOIN_RE = re.compile(r"\b(?:from|join)\s+([a-zA-Z0-9_.\"`]+)", re.I)
_LIMIT_RE = re.compile(r"\blimit\s+(\d+)\b", re.I)
_SELECT_STAR_RE = re.compile(r"\bselect\s+(?:distinct\s+)?(?:\w+\.)?\*", re.I)
_AGG_RE = re.compile(r"\b(?:sum|avg|count|min|max|median|stddev|variance)\s*\(", re.I)


def _strip_literals_and_comments(sql: str) -> str:
    no_comments = _COMMENT_RE.sub(" ", sql)
    return _STRING_LIT_RE.sub("''", no_comments)


def _extract_tables_regex(sql_clean: str) -> List[str]:
    tables: List[str] = []
    for match in _FROM_JOIN_RE.finditer(sql_clean):
        raw = match.group(1).strip('"`').lower()
        if raw and raw not in {"select", "unnest", "generate_series"} and not raw.startswith("("):
            tables.append(raw)
    return sorted(set(tables))


class SQLFirewall:
    """Zero-trust SQL validator that enforces read-only, scoped, PII-safe execution."""

    def __init__(
        self,
        allowed_tables: Optional[Set[str]] = None,
        forbidden_columns: Optional[Set[str]] = None,
        max_limit: int = 100,
        require_aggregate: bool = False,
        allow_select_star: bool = False,
        dialect: str = "postgres",
    ) -> None:
        self.allowed_tables = {t.lower() for t in allowed_tables} if allowed_tables is not None else None
        self.forbidden_columns = {c.lower() for c in forbidden_columns} if forbidden_columns else set()
        self.max_limit = max_limit
        self.require_aggregate = require_aggregate
        self.allow_select_star = allow_select_star
        self.dialect = dialect

    def validate(self, raw_sql: str, require_tenant_column: Optional[str] = None, tenant_id: Optional[str] = None) -> ValidationResult:
        if not raw_sql or not raw_sql.strip():
            raise SQLFirewallError("Empty SQL query rejected.")

        # 1. Reject comments to prevent obfuscated payloads
        if _COMMENT_RE.search(raw_sql):
            raise SQLFirewallError("SQL comments (--, /* */, #) are forbidden.")

        # 2. Strip trailing single semicolon; reject stacked multi-statement queries
        candidate = raw_sql.strip()
        if candidate.endswith(";"):
            candidate = candidate[:-1].strip()
        clean = _strip_literals_and_comments(candidate)
        if ";" in clean:
            raise SQLFirewallError("Multiple stacked SQL statements are forbidden.")

        # 3. Must begin with SELECT or WITH
        first_token = clean.lstrip().split(None, 1)[0].lower() if clean.strip() else ""
        if first_token not in {"select", "with"}:
            raise SQLFirewallError(f"Only SELECT/WITH read-only queries are allowed (got '{first_token}').")

        # 4. Forbidden keywords & functions
        tokens = [t.lower() for t in _IDENT_RE.findall(clean)]
        token_set = set(tokens)
        bad_kw = token_set & _FORBIDDEN_KEYWORDS
        if bad_kw:
            raise SQLFirewallError(f"Forbidden SQL keyword(s) detected: {sorted(bad_kw)}")

        for fn in _FORBIDDEN_FUNCTIONS:
            if re.search(rf"\b{re.escape(fn)}\s*\(", clean, re.I):
                raise SQLFirewallError(f"Forbidden SQL function '{fn}()' detected.")

        # 5. Block SELECT * unless explicitly allowed (Blind Mode on safe tables)
        if not self.allow_select_star and _SELECT_STAR_RE.search(clean):
            raise SQLFirewallError("SELECT * is forbidden; specify explicit non-PII columns or aggregates.")

        # 6. Check tables & system schemas via sqlglot (if available) + regex fallback
        engine = "deterministic"
        tables: List[str]
        column_names: List[str] = []

        if _HAS_SQLGLOT:
            engine = "sqlglot"
            try:
                parsed = sqlglot.parse_one(candidate, read=self.dialect)
            except Exception as exc:
                raise SQLFirewallError(f"SQL syntax rejected by AST parser: {exc}") from exc

            if not isinstance(parsed, (exp.Select, exp.Union)):
                raise SQLFirewallError(f"AST root must be SELECT/UNION (got {type(parsed).__name__}).")

            tables = sorted({
                (f"{t.db}.{t.name}" if t.db else t.name).lower()
                for t in parsed.find_all(exp.Table)
                if t.name
            })
            column_names = sorted({c.name.lower() for c in parsed.find_all(exp.Column) if c.name})
        else:
            tables = _extract_tables_regex(clean)
            # Extract non-keyword identifiers as conservative column candidates
            sql_noise = {
                "select", "from", "where", "and", "or", "group", "by", "order", "limit",
                "offset", "as", "on", "join", "inner", "left", "right", "outer", "full",
                "cross", "with", "case", "when", "then", "else", "end", "asc", "desc",
                "having", "distinct", "in", "is", "not", "null", "true", "false", "between",
                "like", "ilike", "union", "all", "cast", "sum", "avg", "count", "min", "max",
                "coalesce", "round", "date_trunc", "over", "partition",
            }
            table_leafs = {t.split(".")[-1] for t in tables}
            column_names = sorted(t for t in token_set if t not in sql_noise and t not in table_leafs)

        # 7. Reject system catalogs
        for tbl in tables:
            parts = tbl.split(".")
            if any(p in _SYSTEM_SCHEMAS for p in parts):
                raise SQLFirewallError(f"Access to system catalog/table '{tbl}' is forbidden.")

        # 8. Enforce table allowlist if configured
        if self.allowed_tables is not None:
            if not tables:
                raise SQLFirewallError("Query must reference at least one allowlisted table.")
            for tbl in tables:
                leaf = tbl.split(".")[-1]
                if tbl not in self.allowed_tables and leaf not in self.allowed_tables:
                    raise SQLFirewallError(f"Table '{tbl}' is not in the workspace allowlist.")

        # 9. Block PII / forbidden columns
        blocked_pii: List[str] = []
        for col in column_names:
            if col in self.forbidden_columns:
                blocked_pii.append(col)
                continue
            pii_tag = classify_column_pii(col)
            if pii_tag in {"PII_FORBID", "PII_MASK"}:
                blocked_pii.append(col)
        if blocked_pii:
            raise SQLFirewallError(f"Query accesses restricted PII/secret column(s): {sorted(set(blocked_pii))}")

        # 10. Require aggregation if policy mandates Aggregate-Only Mode
        if self.require_aggregate and not _AGG_RE.search(clean):
            raise SQLFirewallError("Aggregate-Only policy requires aggregate functions (SUM, AVG, COUNT, MIN, MAX).")

        # 11. Tenant isolation check for multi-tenant OLAP tables
        if require_tenant_column and tenant_id:
            if not re.search(rf"\b{re.escape(require_tenant_column)}\s*=\s*['\"]?{re.escape(tenant_id)}['\"]?", candidate, re.I):
                raise SQLFirewallError(f"Missing mandatory tenant isolation filter on '{require_tenant_column}'.")

        # 12. Enforce mandatory LIMIT cap
        safe_sql = candidate
        limit_match = _LIMIT_RE.search(clean)
        if limit_match:
            requested = int(limit_match.group(1))
            enforced = min(requested, self.max_limit)
            if requested > self.max_limit:
                safe_sql = _LIMIT_RE.sub(f"LIMIT {enforced}", candidate)
        else:
            enforced = self.max_limit
            safe_sql = f"{candidate} LIMIT {enforced}"

        return ValidationResult(
            safe_sql=safe_sql,
            tables_accessed=tables,
            pii_columns_blocked=[],
            enforced_limit=enforced,
            engine=engine,
        )
