"""Semantic Query DSL Compiler — LLM emits JSON intent, server builds deterministic SQL.

This is the safest pattern for shop owners: the LLM NEVER writes raw SQL strings.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Tuple

_SAFE_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_ALLOWED_OPS = {"=", "!=", ">", ">=", "<", "<=", "in", "between"}


class SemanticCompileError(ValueError):
    """Raised when a semantic query JSON cannot be safely compiled."""


@dataclass(frozen=True)
class SemanticMetric:
    name: str
    expression_sql: str  # Server-owned expression, never user/LLM supplied
    table: str
    allowed_dimensions: Tuple[str, ...]
    date_column: str = "order_date"
    tenant_column: str = "org_id"
    description: str = ""


@dataclass
class SemanticQueryDSL:
    metrics: List[str]
    dimensions: List[str] = field(default_factory=list)
    filters: List[Dict[str, Any]] = field(default_factory=list)
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    order_by: Optional[str] = None
    order_dir: Literal["asc", "desc"] = "desc"
    limit: int = 50


# Default Canonical Commerce metrics for Online/Offline Shop Owners
DEFAULT_COMMERCE_METRICS: Dict[str, SemanticMetric] = {
    "gross_revenue": SemanticMetric(
        name="gross_revenue",
        expression_sql="SUM(gross_amount)",
        table="unified_orders",
        allowed_dimensions=("channel", "status", "currency", "order_date"),
        description="Total gross sales before discounts and returns",
    ),
    "net_profit": SemanticMetric(
        name="net_profit",
        expression_sql="SUM(net_profit_est)",
        table="unified_orders",
        allowed_dimensions=("channel", "status", "currency", "order_date"),
        description="Estimated net profit after fees, discounts, refunds, and shipping",
    ),
    "order_count": SemanticMetric(
        name="order_count",
        expression_sql="COUNT(*)",
        table="unified_orders",
        allowed_dimensions=("channel", "status", "currency", "order_date"),
        description="Total number of orders",
    ),
    "avg_order_value": SemanticMetric(
        name="avg_order_value",
        expression_sql="AVG(gross_amount)",
        table="unified_orders",
        allowed_dimensions=("channel", "status", "currency", "order_date"),
        description="Average order value (AOV)",
    ),
    "total_refunds": SemanticMetric(
        name="total_refunds",
        expression_sql="SUM(refund_amount)",
        table="unified_orders",
        allowed_dimensions=("channel", "status", "currency", "order_date"),
        description="Total refunded amount across channels",
    ),
    "units_sold": SemanticMetric(
        name="units_sold",
        expression_sql="SUM(quantity)",
        table="unified_order_items",
        allowed_dimensions=("channel", "category", "sku", "product_name"),
        description="Total units sold",
    ),
}


class SemanticCompiler:
    """Compiles a validated SemanticQueryDSL object into parameterized SQL."""

    def __init__(self, metrics: Optional[Dict[str, SemanticMetric]] = None, max_limit: int = 100) -> None:
        self.metrics = metrics or DEFAULT_COMMERCE_METRICS
        self.max_limit = max_limit

    def compile(self, dsl: SemanticQueryDSL, tenant_id: str) -> Tuple[str, Dict[str, Any]]:
        if not dsl.metrics:
            raise SemanticCompileError("At least one metric is required.")

        selected_metrics: List[SemanticMetric] = []
        for m in dsl.metrics:
            if m not in self.metrics:
                raise SemanticCompileError(f"Unknown metric '{m}'. Allowed: {sorted(self.metrics)}")
            selected_metrics.append(self.metrics[m])

        target_table = selected_metrics[0].table
        if any(m.table != target_table for m in selected_metrics):
            raise SemanticCompileError("All metrics in a single query must belong to the same semantic table.")

        allowed_dims = set(selected_metrics[0].allowed_dimensions)
        for d in dsl.dimensions:
            if d not in allowed_dims or not _SAFE_IDENT_RE.match(d):
                raise SemanticCompileError(f"Dimension '{d}' is not allowed for table '{target_table}'.")

        date_col = selected_metrics[0].date_column
        tenant_col = selected_metrics[0].tenant_column

        select_parts = [f"{d} AS {d}" for d in dsl.dimensions]
        select_parts.extend(f"{m.expression_sql} AS {m.name}" for m in selected_metrics)

        params: Dict[str, Any] = {"tenant_id": tenant_id}
        where_parts = [f"{tenant_col} = :tenant_id"]

        if dsl.date_from:
            params["date_from"] = dsl.date_from
            where_parts.append(f"{date_col} >= :date_from")
        if dsl.date_to:
            params["date_to"] = dsl.date_to
            where_parts.append(f"{date_col} <= :date_to")

        for idx, flt in enumerate(dsl.filters):
            col = str(flt.get("field", ""))
            op = str(flt.get("op", "=")).lower()
            if col not in allowed_dims or not _SAFE_IDENT_RE.match(col):
                raise SemanticCompileError(f"Filter field '{col}' is not allowlisted.")
            if op not in _ALLOWED_OPS:
                raise SemanticCompileError(f"Filter operator '{op}' is not allowed.")
            val = flt.get("value")
            if op == "in":
                if not isinstance(val, list) or not val:
                    raise SemanticCompileError("Filter operator 'in' requires a non-empty list.")
                ph_list = []
                for j, item in enumerate(val[:25]):
                    key = f"f_{idx}_{j}"
                    params[key] = item
                    ph_list.append(f":{key}")
                where_parts.append(f"{col} IN ({', '.join(ph_list)})")
            elif op == "between":
                if not isinstance(val, list) or len(val) != 2:
                    raise SemanticCompileError("Filter operator 'between' requires a 2-item list.")
                params[f"f_{idx}_a"] = val[0]
                params[f"f_{idx}_b"] = val[1]
                where_parts.append(f"{col} BETWEEN :f_{idx}_a AND :f_{idx}_b")
            else:
                key = f"f_{idx}"
                params[key] = val
                where_parts.append(f"{col} {op} :{key}")

        sql = f"SELECT {', '.join(select_parts)} FROM {target_table} WHERE {' AND '.join(where_parts)}"
        if dsl.dimensions:
            sql += f" GROUP BY {', '.join(dsl.dimensions)}"

        valid_order_targets = set(dsl.dimensions) | {m.name for m in selected_metrics}
        if dsl.order_by:
            if dsl.order_by not in valid_order_targets:
                raise SemanticCompileError(f"ORDER BY target '{dsl.order_by}' is not in selected columns.")
            direction = "ASC" if dsl.order_dir.lower() == "asc" else "DESC"
            sql += f" ORDER BY {dsl.order_by} {direction}"

        limit = max(1, min(int(dsl.limit), self.max_limit))
        sql += f" LIMIT {limit}"
        return sql, params
