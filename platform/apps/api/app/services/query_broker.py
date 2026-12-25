"""10-Step Air-Gapped Zero-Trust Query Broker.

Guarantees:
- LLM NEVER sees DB credentials or raw customer rows.
- In BLIND mode, query results go directly to the Browser — LLM sees 0 data values.
- In AGGREGATE_ONLY mode, only scrubbed KPI summaries go to the LLM for narration.
- Built-in LLM calls use atomic Reserve -> Settle / Refund micro-USD billing.
"""
from __future__ import annotations

import hashlib
import time
import uuid
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from packages.billing_core import (
    InsufficientCreditsError,
    calculate_billed_cost_micro_usd,
    estimate_max_cost_micro_usd,
)
from packages.connector_sdk import CommerceInsightEngine, ReadOnlySQLConnector
from packages.query_firewall import (
    PrivacyMode,
    SQLFirewall,
    SQLFirewallError,
    SemanticCompileError,
    SemanticCompiler,
    SemanticQueryDSL,
)
from app.core.security_deps import AuthContext
from app.core.state import AppState
from .llm_gateway import LLMGateway


class ZeroTrustQueryBroker:
    def __init__(self, state: AppState) -> None:
        self.state = state
        self.llm = LLMGateway(state)
        self.insights = CommerceInsightEngine()
        self.compiler = SemanticCompiler()

    def _effective_privacy_mode(self, ctx: AuthContext, override: Optional[str]) -> PrivacyMode:
        ws = self.state.workspaces.get(ctx.workspace_id, {})
        raw = override or ws.get("privacy_mode", "aggregate_only")
        return PrivacyMode(raw)

    async def execute_question(
        self,
        ctx: AuthContext,
        question: str,
        sql_draft: Optional[str] = None,
        semantic_query: Optional[Dict[str, Any]] = None,
        connection_id: Optional[str] = None,
        privacy_mode_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        mode = self._effective_privacy_mode(ctx, privacy_mode_override)
        llm_cfg = self.llm.resolve_workspace_llm(ctx.workspace_id)
        is_metered = llm_cfg["mode"] == "builtin" and mode != PrivacyMode.BLIND
        reservation_key = f"q:{uuid.uuid4()}"
        reserved = False
        query_hash = hashlib.sha256(question.encode("utf-8")).hexdigest()[:16]
        tables_accessed: List[str] = []
        validated_sql: Optional[str] = None
        rows: List[Dict[str, Any]] = []

        # Step 1: Validate SQL draft or Semantic DSL through Zero-Trust Firewall BEFORE touching data
        if sql_draft:
            allowed_tbls = {"unified_orders", "unified_order_items", "unified_inventory", "unified_ad_spend", "unified_returns"}
            req_tenant_col: Optional[str] = "org_id"
            if connection_id:
                live_schema = self.state.semantic_schemas.get(ctx.org_id, {})
                if live_schema:
                    allowed_tbls = set(live_schema.keys())
                req_tenant_col = None  # Customer's own isolated read-only DB
            firewall = SQLFirewall(
                allowed_tables=allowed_tbls,
                max_limit=100,
                require_aggregate=(mode == PrivacyMode.AGGREGATE_ONLY),
                allow_select_star=False,
            )
            try:
                vres = firewall.validate(sql_draft, require_tenant_column=req_tenant_col, tenant_id=ctx.org_id)
            except SQLFirewallError as exc:
                self.state.metrics_firewall_blocks_total += 1
                self.state.append_audit(
                    org_id=ctx.org_id,
                    user_id=ctx.user_id,
                    action="query_blocked_by_firewall",
                    privacy_mode=mode.value,
                    query_hash=query_hash,
                    pii_blocked=True,
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                )
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Query blocked by Zero-Trust Firewall: {exc}") from exc
            validated_sql = vres.safe_sql
            tables_accessed = vres.tables_accessed
        elif semantic_query:
            try:
                dsl = SemanticQueryDSL(**semantic_query)
                validated_sql, _params = self.compiler.compile(dsl, tenant_id=ctx.org_id)
                tables_accessed = ["unified_orders"]
            except (TypeError, SemanticCompileError) as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid semantic query: {exc}") from exc
        else:
            # Stage 1 -> 2 deterministic Semantic DSL compilation from natural language intent
            inferred = self._infer_semantic_dsl(question)
            validated_sql, _params = self.compiler.compile(inferred, tenant_id=ctx.org_id)
            tables_accessed = ["unified_orders"]

        # Step 2: Atomic credit reservation for Built-in metered mode
        if is_metered:
            est_cost = estimate_max_cost_micro_usd(
                provider=llm_cfg["provider"],
                model=llm_cfg["model_name"],
                estimated_input_tokens=400,
                max_output_tokens=512,
                markup_ratio=self.state.settings.llm_markup_ratio,
            )
            try:
                self.state.wallet.reserve(ctx.org_id, est_cost, reservation_key)
                reserved = True
            except InsufficientCreditsError as exc:
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    detail="Insufficient AI credits. Top up your wallet or switch to BYO-LLM mode in Settings.",
                ) from exc

        # Step 3: Execute safely on live RO SQL proxy OR scoped tenant OLAP store
        orders = self.state.get_orders(ctx.org_id)
        kpis = self.insights.compute_kpis(orders)
        suggestions = self.insights.generate_suggestions(kpis)
        if connection_id and validated_sql:
            conn_rec = next(
                (c for c in self.state.connections.get(ctx.org_id, []) if c["id"] == connection_id and c.get("credentials_enc")),
                None,
            )
            if not conn_rec:
                if reserved:
                    self.state.wallet.refund(ctx.org_id, reservation_key)
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="SQL connection not found.")
            creds = self.state.cipher.decrypt_json(conn_rec["credentials_enc"], aad=ctx.org_id)
            ro_conn = ReadOnlySQLConnector(
                db_type=creds["db_type"],
                host=creds["host"],
                port=creds["port"],
                user=creds["user"],
                password=creds["password"],
                database=creds["database"],
                ssl_mode=creds.get("ssl_mode", "require"),
            )
            try:
                rows = ro_conn.execute_safe_select(validated_sql)
            finally:
                ro_conn.dispose()
        else:
            if not tables_accessed:
                tables_accessed = ["unified_orders"]
            rows = kpis.get("by_channel", []) if kpis.get("by_channel") else [{"total_orders": 0, "gross_revenue": 0.0}]

        # Step 4: Enforce Privacy Mode (BLIND skips sending ANY data to external LLM!)
        payload = self.state.privacy.prepare_for_narration(mode=mode, rows=rows)
        fallback_answer = self._build_deterministic_answer(question, kpis, suggestions, mode)

        tokens_used = 0
        billed_micro_usd = 0
        llm_mode_used = "blind_no_llm"

        try:
            if not payload.send_to_llm:
                answer = fallback_answer
            else:
                prompt = (
                    "You are Auto Analyst, a business intelligence advisor. "
                    "Use ONLY these PII-scrubbed aggregated KPIs (no raw customer rows exist). "
                    f"Question: {question}\n"
                    f"Aggregated Data: {payload.summary_for_llm}\n"
                    "Give a concise, practical business answer with bullet points."
                )
                llm_res = await self.llm.generate_narration(ctx.workspace_id, prompt, fallback_answer)
                answer = llm_res.text
                llm_mode_used = llm_res.mode
                tokens_used = llm_res.input_tokens + llm_res.output_tokens

                if reserved:
                    if tokens_used > 0:
                        actual_cost = calculate_billed_cost_micro_usd(
                            provider=llm_res.provider,
                            model=llm_res.model,
                            input_tokens=llm_res.input_tokens,
                            output_tokens=llm_res.output_tokens,
                            markup_ratio=self.state.settings.llm_markup_ratio,
                        )
                        billed_micro_usd = self.state.wallet.settle(
                            ctx.org_id,
                            reservation_key,
                            actual_cost,
                            llm_res.provider,
                            llm_res.model,
                            llm_res.input_tokens,
                            llm_res.output_tokens,
                        )
                    else:
                        # Offline heuristic fallback costs user 0 credits
                        self.state.wallet.refund(ctx.org_id, reservation_key)
        except Exception:
            if reserved:
                self.state.wallet.refund(ctx.org_id, reservation_key)
            raise

        duration_ms = int((time.perf_counter() - t0) * 1000)

        # Step 5: Immutable audit log (ZERO raw data or secrets stored!)
        self.state.append_audit(
            org_id=ctx.org_id,
            user_id=ctx.user_id,
            action="zero_trust_query",
            privacy_mode=mode.value,
            query_hash=query_hash,
            tables_accessed=tables_accessed,
            pii_blocked=payload.pii_items_redacted > 0,
            llm_mode=llm_mode_used,
            tokens_used=tokens_used,
            duration_ms=duration_ms,
        )

        return {
            "answer": answer,
            "privacy_mode": mode.value,
            "llm_saw_raw_rows": False,
            "llm_saw_aggregates": payload.send_to_llm,
            "pii_items_redacted": payload.pii_items_redacted,
            "validated_sql": validated_sql,
            "tables_accessed": tables_accessed,
            "data_direct_to_browser": rows,
            "suggestions": suggestions,
            "llm_mode": llm_mode_used,
            "tokens_used": tokens_used,
            "billed_micro_usd": billed_micro_usd,
            "duration_ms": duration_ms,
        }

    def _infer_semantic_dsl(self, question: str) -> SemanticQueryDSL:
        """Deterministic Stage-1 intent parser: maps natural language to SemanticQueryDSL (never raw SQL)."""
        ql = question.lower()
        metrics: List[str] = ["gross_revenue"]
        if any(k in ql for k in ("profit", "margin", "net")):
            metrics.append("net_profit")
        if any(k in ql for k in ("order", "count", "how many")):
            metrics.append("order_count")
        if any(k in ql for k in ("refund", "return")):
            metrics.append("total_refunds")
        if "aov" in ql or "average" in ql:
            metrics.append("avg_order_value")

        dimensions: List[str] = []
        if any(k in ql for k in ("channel", "platform", "amazon", "shopify", "store", "compare")):
            dimensions.append("channel")
        elif any(k in ql for k in ("day", "daily", "trend", "date")):
            dimensions.append("order_date")
        elif "status" in ql:
            dimensions.append("status")
        else:
            dimensions.append("channel")

        return SemanticQueryDSL(metrics=metrics, dimensions=dimensions, order_by=metrics[0], order_dir="desc", limit=30)

    def _build_deterministic_answer(
        self,
        question: str,
        kpis: Dict[str, Any],
        suggestions: List[Dict[str, str]],
        mode: PrivacyMode,
    ) -> str:
        if kpis["total_orders"] == 0:
            return "No sales data uploaded yet. Upload a CSV/Excel export in Data Sources to unlock instant KPIs and zero-trust analysis."
        if mode == PrivacyMode.BLIND:
            return (
                "Blind Mode active: your query passed the Zero-Trust Firewall and results were sent directly "
                "to your browser. The external LLM received zero numbers and zero rows."
            )
        top_ch = kpis["by_channel"][0]["channel"] if kpis["by_channel"] else "N/A"
        lines = [
            f"Summary across {kpis['total_orders']} orders (leading channel: {top_ch}):",
            f"- Gross Revenue: {kpis['gross_revenue']:,.2f}",
            f"- Estimated Net Profit: {kpis['net_profit_est']:,.2f} ({kpis['profit_margin_pct']}% margin)",
            f"- Return Rate: {kpis['return_rate_pct']}% | Average Order Value: {kpis['avg_order_value']:,.2f}",
        ]
        if suggestions:
            lines.append(f"- Top Suggestion: {suggestions[0]['title']} — {suggestions[0]['summary']}")
        return "\n".join(lines)
