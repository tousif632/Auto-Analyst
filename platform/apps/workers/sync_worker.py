"""Async Commerce Sync Worker — incremental Amazon/Shopify/WooCommerce sync + KPI precompute."""
from __future__ import annotations

import asyncio
import logging
from typing import Dict, List

from packages.connector_sdk import CommerceInsightEngine, TenantOLAPStore, UnifiedOrder

logger = logging.getLogger("auto_analyst.sync_worker")


class SyncWorker:
    def __init__(self, olap_dir: str = "data/olap") -> None:
        self.olap = TenantOLAPStore(base_dir=olap_dir)
        self.insights = CommerceInsightEngine()

    async def process_batch(self, org_id: str, orders: List[UnifiedOrder]) -> Dict:
        """Persist pseudonymized orders into tenant OLAP file & recompute instant suggestions."""
        count = self.olap.upsert_orders(org_id, orders)
        all_orders = self.olap.load_orders(org_id)
        kpis = self.insights.compute_kpis(all_orders)
        suggestions = self.insights.generate_suggestions(kpis)
        logger.info("Synced %d orders for org=%s (total=%d)", count, org_id, len(all_orders))
        return {"rows_ingested": count, "kpis": kpis, "suggestions": suggestions}


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO)
    logger.info("Auto Analyst sync_worker ready (connect REDIS_URL queue for continuous polling).")
    asyncio.get_event_loop().run_forever()
