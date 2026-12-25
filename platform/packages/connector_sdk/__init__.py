"""Connector SDK — Read-only SQL connectors, E-Commerce connectors, OLAP store & CSV mapper."""
from .base import BaseConnector, ConnectionCheckResult
from .sql_connector import ReadOnlySQLConnector
from .commerce_schema import UnifiedOrder, CommerceInsightEngine
from .csv_ingester import detect_platform_template, normalize_sales_csv, normalize_sales_bytes, hash_customer_identifier
from .olap_store import TenantOLAPStore
from .commerce_connectors import ShopifyConnector, AmazonSPAPIConnector, WooCommerceConnector

__all__ = [
    "BaseConnector",
    "ConnectionCheckResult",
    "ReadOnlySQLConnector",
    "UnifiedOrder",
    "CommerceInsightEngine",
    "detect_platform_template",
    "normalize_sales_csv",
    "normalize_sales_bytes",
    "hash_customer_identifier",
    "TenantOLAPStore",
    "ShopifyConnector",
    "AmazonSPAPIConnector",
    "WooCommerceConnector",
]
