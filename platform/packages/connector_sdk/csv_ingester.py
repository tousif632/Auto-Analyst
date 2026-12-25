"""Smart CSV Auto-Mapper for Amazon, Shopify, WooCommerce, and Offline POS exports.

Hashes order IDs and customer identifiers IMMEDIATELY on ingest so raw PII never
enters the OLAP store or vector database.
"""
from __future__ import annotations

import csv
import hashlib
import io
from typing import Dict, List, Optional, Tuple

from .commerce_schema import UnifiedOrder

_TEMPLATES: Dict[str, Dict[str, List[str]]] = {
    "amazon": {
        "order_id": ["amazon-order-id", "order_id", "order id"],
        "date": ["purchase-date", "order_date", "order date", "date"],
        "gross": ["item-price", "item_price", "gross_amount", "total", "sales"],
        "fee": ["commission", "marketplace_fee", "fba_fee", "fees", "fee"],
        "refund": ["refund", "refund_amount", "return_amount"],
        "shipping": ["shipping-price", "shipping_cost", "shipping"],
        "discount": ["item-promotion-discount", "discount", "discount_amount"],
        "sku": ["sku", "asin", "seller-sku"],
        "product": ["product-name", "product_name", "title", "item_name"],
        "qty": ["quantity", "qty", "units"],
        "status": ["order-status", "status"],
        "customer": ["buyer-email", "customer_email", "customer_id", "buyer"],
    },
    "shopify": {
        "order_id": ["name", "order_id", "order number", "id"],
        "date": ["created at", "order_date", "date"],
        "gross": ["total", "subtotal", "gross_amount"],
        "fee": ["transaction_fee", "marketplace_fee", "fees"],
        "refund": ["refunded amount", "refund_amount", "refund"],
        "shipping": ["shipping", "shipping_cost"],
        "discount": ["discount amount", "discount", "discount_amount"],
        "sku": ["lineitem sku", "sku"],
        "product": ["lineitem name", "product_name", "product"],
        "qty": ["lineitem quantity", "quantity", "qty"],
        "status": ["financial status", "status"],
        "customer": ["email", "customer_email", "customer"],
    },
    "woocommerce": {
        "order_id": ["order id", "order_number", "order_id"],
        "date": ["order date", "date_created", "date"],
        "gross": ["order total", "total", "gross_amount"],
        "fee": ["fee", "fees", "marketplace_fee"],
        "refund": ["refund", "refund_amount"],
        "shipping": ["shipping total", "shipping_cost", "shipping"],
        "discount": ["discount total", "discount", "discount_amount"],
        "sku": ["sku", "product_sku"],
        "product": ["item name", "product_name", "product"],
        "qty": ["quantity", "qty"],
        "status": ["order status", "status"],
        "customer": ["billing email", "email", "customer_id"],
    },
    "offline_pos": {
        "order_id": ["invoice_no", "bill_no", "receipt_id", "order_id", "id"],
        "date": ["bill_date", "invoice_date", "order_date", "date"],
        "gross": ["amount", "gross_amount", "net_sales", "total", "revenue", "price"],
        "fee": ["fee", "fees", "marketplace_fee", "payment_fee"],
        "refund": ["refund", "refund_amount", "return_amount"],
        "shipping": ["shipping", "shipping_cost", "delivery_fee"],
        "discount": ["discount", "discount_amount"],
        "sku": ["sku", "item_code", "barcode"],
        "product": ["product", "product_name", "item", "item_name"],
        "qty": ["qty", "quantity", "units"],
        "status": ["status", "payment_status"],
        "customer": ["customer_phone", "phone", "customer_email", "email", "customer_id"],
        "cogs": ["cogs", "cost", "cost_price", "unit_cost"],
        "category": ["category", "group", "department"],
        "channel": ["channel", "source", "platform", "store"],
    },
}


def hash_customer_identifier(raw_identifier: str, tenant_salt: str) -> str:
    """Create a deterministic per-tenant pseudonymized token — zero raw PII stored."""
    cleaned = (raw_identifier or "").strip().lower()
    if not cleaned:
        return ""
    return hashlib.sha256(f"{tenant_salt}:{cleaned}".encode("utf-8")).hexdigest()[:24]


def _to_float(val: object) -> float:
    if val is None:
        return 0.0
    s = str(val).replace(",", "").replace("₹", "").replace("$", "").strip()
    try:
        return float(s) if s else 0.0
    except ValueError:
        return 0.0


def _to_int(val: object, default: int = 1) -> int:
    try:
        n = int(float(str(val).strip()))
        return max(1, n)
    except Exception:
        return default


def detect_platform_template(headers: List[str]) -> str:
    lower = {h.strip().lower() for h in headers}
    if "amazon-order-id" in lower or "asin" in lower or "seller-sku" in lower:
        return "amazon"
    if "lineitem sku" in lower or "financial status" in lower:
        return "shopify"
    if "billing email" in lower and "order total" in lower:
        return "woocommerce"
    return "offline_pos"


def _find_col(row_lower: Dict[str, str], aliases: List[str]) -> Optional[str]:
    for alias in aliases:
        if alias in row_lower and row_lower[alias] != "":
            return row_lower[alias]
    return None


def normalize_sales_csv(
    csv_text: str,
    tenant_salt: str,
    channel_override: Optional[str] = None,
    currency: str = "INR",
) -> Tuple[str, List[UnifiedOrder]]:
    """Parse any supported sales CSV into pseudonymized UnifiedOrder records."""
    reader = csv.DictReader(io.StringIO(csv_text))
    headers = list(reader.fieldnames or [])
    detected = detect_platform_template(headers)
    mapping = _TEMPLATES[detected]

    orders: List[UnifiedOrder] = []
    for idx, row in enumerate(reader):
        rl = {k.strip().lower(): (v.strip() if isinstance(v, str) else "") for k, v in row.items() if k}
        raw_oid = _find_col(rl, mapping["order_id"]) or f"{detected}_{idx}"
        raw_date = (_find_col(rl, mapping["date"]) or "2026-01-01")[:10]
        raw_cust = _find_col(rl, mapping["customer"]) or ""
        ch = channel_override or (_find_col(rl, mapping.get("channel", [])) or detected).lower()

        gross = _to_float(_find_col(rl, mapping["gross"]))
        fee = _to_float(_find_col(rl, mapping["fee"]))
        refund = _to_float(_find_col(rl, mapping["refund"]))
        shipping = _to_float(_find_col(rl, mapping["shipping"]))
        discount = _to_float(_find_col(rl, mapping["discount"]))
        cogs = _to_float(_find_col(rl, mapping.get("cogs", ["cogs", "cost"])))
        qty = _to_int(_find_col(rl, mapping["qty"]), default=1)
        sku = _find_col(rl, mapping["sku"]) or f"SKU-{idx}"
        product = _find_col(rl, mapping["product"]) or sku
        category = _find_col(rl, mapping.get("category", ["category"])) or "General"
        status = _find_col(rl, mapping["status"]) or "completed"

        orders.append(
            UnifiedOrder(
                order_id_hash=hash_customer_identifier(raw_oid, tenant_salt),
                channel=ch,
                order_date=raw_date,
                currency=currency.upper(),
                gross_amount=gross,
                discount_amount=discount,
                marketplace_fee=fee,
                shipping_cost=shipping,
                refund_amount=refund,
                cogs_amount=cogs,
                status=status,
                sku=sku,
                product_name=product,
                category=category,
                quantity=qty,
                customer_token=hash_customer_identifier(raw_cust, tenant_salt),
            )
        )

    return detected, orders


def normalize_sales_bytes(
    raw_bytes: bytes,
    filename: str,
    tenant_salt: str,
    channel_override: Optional[str] = None,
    currency: str = "INR",
) -> Tuple[str, List[UnifiedOrder]]:
    """Accept CSV or Excel (.xlsx/.xls) sales exports seamlessly."""
    lower = (filename or "").lower()
    if lower.endswith((".xlsx", ".xls")):
        import pandas as pd

        df = pd.read_excel(io.BytesIO(raw_bytes))
        csv_text = df.to_csv(index=False)
    else:
        csv_text = raw_bytes.decode("utf-8-sig")
    return normalize_sales_csv(csv_text, tenant_salt=tenant_salt, channel_override=channel_override, currency=currency)
