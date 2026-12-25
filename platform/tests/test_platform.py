"""Comprehensive verification suite for Auto Analyst Platform (Phase 0 + Phase 1)."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import unittest

PLATFORM_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
API_ROOT = os.path.join(PLATFORM_ROOT, "apps", "api")
for p in (PLATFORM_ROOT, API_ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from packages.billing_core import (
    AtomicWalletLedger,
    InsufficientCreditsError,
    LicenseService,
    RazorpayAdapter,
    StripeAdapter,
    calculate_billed_cost_micro_usd,
)
from packages.connector_sdk import CommerceInsightEngine, normalize_sales_csv
from packages.query_firewall import (
    PrivacyMode,
    PrivacyPolicyEngine,
    SQLFirewall,
    SQLFirewallError,
    SemanticCompiler,
    SemanticQueryDSL,
)
from packages.security import (
    EnvelopeCipher,
    LocalMasterKeyAdapter,
    PIIRedactor,
    TokenService,
    classify_column_pii,
    hash_password,
    verify_password,
)
from packages.security.jwt_tokens import generate_ed25519_keypair_b64


class TestSecurityPackage(unittest.TestCase):
    def test_pii_redactor_india_and_global(self) -> None:
        r = PIIRedactor()
        raw = "Buyer rahul@example.com, phone +91 9876543210, PAN ABCDE1234F, Aadhaar 2345 6789 0123, UPI rahul@okaxis, GSTIN 27ABCDE1234F1Z5"
        res = r.redact_text(raw)
        self.assertTrue(res.had_pii)
        self.assertNotIn("rahul@example.com", res.text)
        self.assertNotIn("9876543210", res.text)
        self.assertNotIn("ABCDE1234F", res.text)
        self.assertNotIn("2345 6789 0123", res.text)
        self.assertNotIn("rahul@okaxis", res.text)
        self.assertNotIn("27ABCDE1234F1Z5", res.text)
        self.assertIn("[EMAIL]", res.text)
        self.assertIn("[PAN]", res.text)
        self.assertIn("[GSTIN]", res.text)

    def test_column_sensitivity_classification(self) -> None:
        self.assertEqual(classify_column_pii("password_hash"), "PII_FORBID")
        self.assertEqual(classify_column_pii("aadhaar_number"), "PII_FORBID")
        self.assertEqual(classify_column_pii("customer_email"), "PII_MASK")
        self.assertEqual(classify_column_pii("gross_amount"), "NONE")

    def test_envelope_encryption_and_aad_binding(self) -> None:
        kek = os.urandom(32).hex()
        cipher = EnvelopeCipher(LocalMasterKeyAdapter(kek))
        enc = cipher.encrypt("sk-super-secret-key", aad="ws-123")
        self.assertNotIn("sk-super-secret-key", enc)
        self.assertEqual(cipher.decrypt(enc, aad="ws-123"), "sk-super-secret-key")
        with self.assertRaises(Exception):
            cipher.decrypt(enc, aad="ws-attacker")

    def test_password_hashing(self) -> None:
        h = hash_password("StrongPass!2026")
        self.assertTrue(verify_password("StrongPass!2026", h))
        self.assertFalse(verify_password("WrongPass", h))

    def test_ed25519_jwt_sign_verify_and_tamper_reject(self) -> None:
        priv, pub = generate_ed25519_keypair_b64()
        svc = TokenService(private_key_b64=priv, public_key_b64=pub)
        tok = svc.sign({"sub": "u1", "role": "owner"}, ttl_seconds=60)
        claims = svc.verify(tok)
        self.assertEqual(claims["sub"], "u1")
        # Tamper payload
        parts = tok.split(".")
        tampered = f"{parts[0]}.{parts[1]}x.{parts[2]}"
        with self.assertRaises(ValueError):
            svc.verify(tampered)


class TestQueryFirewall(unittest.TestCase):
    def setUp(self) -> None:
        self.fw = SQLFirewall(
            allowed_tables={"unified_orders"},
            max_limit=50,
            require_aggregate=True,
            allow_select_star=False,
        )

    def test_blocks_unsafe_sql(self) -> None:
        bad_queries = [
            "DROP TABLE unified_orders",
            "SELECT SUM(gross_amount) FROM unified_orders; DELETE FROM unified_orders",
            "SELECT SUM(gross_amount) FROM unified_orders -- bypass",
            "SELECT * FROM unified_orders WHERE org_id = 'org1'",
            "SELECT COUNT(email) FROM unified_orders WHERE org_id = 'org1'",
            "SELECT SUM(gross_amount) FROM pg_catalog.pg_roles",
            "SELECT SUM(gross_amount) FROM secret_table WHERE org_id = 'org1'",
            "SELECT pg_sleep(10), SUM(gross_amount) FROM unified_orders WHERE org_id = 'org1'",
            "SELECT channel, gross_amount FROM unified_orders WHERE org_id = 'org1'",  # not aggregated
            "SELECT SUM(gross_amount) FROM unified_orders",  # missing tenant filter
        ]
        for q in bad_queries:
            with self.subTest(query=q):
                with self.assertRaises(SQLFirewallError):
                    self.fw.validate(q, require_tenant_column="org_id", tenant_id="org1")

    def test_allows_safe_aggregate_and_caps_limit(self) -> None:
        res = self.fw.validate(
            "SELECT channel, SUM(gross_amount) AS rev FROM unified_orders WHERE org_id = 'org1' GROUP BY channel LIMIT 9999",
            require_tenant_column="org_id",
            tenant_id="org1",
        )
        self.assertEqual(res.enforced_limit, 50)
        self.assertIn("LIMIT 50", res.safe_sql)
        self.assertEqual(res.tables_accessed, ["unified_orders"])

    def test_semantic_dsl_compiler(self) -> None:
        compiler = SemanticCompiler()
        sql, params = compiler.compile(
            SemanticQueryDSL(
                metrics=["gross_revenue", "net_profit"],
                dimensions=["channel"],
                filters=[{"field": "status", "op": "=", "value": "completed"}],
                limit=20,
            ),
            tenant_id="tenant-abc",
        )
        self.assertIn("org_id = :tenant_id", sql)
        self.assertIn("SUM(gross_amount)", sql)
        self.assertEqual(params["tenant_id"], "tenant-abc")

    def test_blind_mode_sends_zero_data_to_llm(self) -> None:
        policy = PrivacyPolicyEngine()
        payload = policy.prepare_for_narration(
            PrivacyMode.BLIND,
            [{"channel": "amazon", "gross_revenue": 999999}],
        )
        self.assertFalse(payload.send_to_llm)
        self.assertEqual(payload.summary_for_llm, {})

        sanitized = policy.sanitize_schema_metadata({
            "users": [
                {"name": "id", "type": "uuid", "pii_tag": "NONE"},
                {"name": "password_hash", "type": "text", "pii_tag": "PII_FORBID"},
            ]
        })
        self.assertEqual([c["name"] for c in sanitized["users"]], ["id"])


class TestBillingCore(unittest.TestCase):
    def test_atomic_wallet_reserve_settle_refund_and_idempotency(self) -> None:
        w = AtomicWalletLedger()
        self.assertTrue(w.topup("org1", 1_000_000, "evt_1"))
        self.assertFalse(w.topup("org1", 1_000_000, "evt_1"))  # duplicate rejected!
        self.assertEqual(w.get_wallet("org1")["balance_micro_usd"], 1_000_000)

        w.reserve("org1", 400_000, "req_1")
        with self.assertRaises(InsufficientCreditsError):
            w.reserve("org1", 700_000, "req_2")  # only 600k available!

        charged = w.settle("org1", "req_1", 120_000, "google", "gemini-2.5-flash-lite", 1000, 500)
        self.assertEqual(charged, 120_000)
        self.assertEqual(w.get_wallet("org1")["available_micro_usd"], 880_000)

        w.reserve("org1", 200_000, "req_fail")
        w.refund("org1", "req_fail")
        self.assertEqual(w.get_wallet("org1")["available_micro_usd"], 880_000)

    def test_exact_micro_usd_pricing(self) -> None:
        cost = calculate_billed_cost_micro_usd("google", "gemini-2.5-flash-lite", 1000, 1000, markup_ratio=0.35)
        # (100 + 400) * 1.35 = 675
        self.assertEqual(cost, 675)

    def test_license_jwt_offline_verify(self) -> None:
        priv, pub = generate_ed25519_keypair_b64()
        lic = LicenseService(private_key_b64=priv, public_key_b64=pub)
        tok = lic.issue_license("org1", "pro", edition="onprem_docker")
        claims = lic.verify_license(tok)
        self.assertEqual(claims.plan_tier, "pro")
        self.assertTrue(claims.features["blind_mode"])
        self.assertEqual(claims.max_seats, 5)

    def test_webhook_hmac_verification(self) -> None:
        body = b'{"event":"payment.captured"}'
        rzp = RazorpayAdapter(webhook_secret="whsec_rzp_123")
        sig = hmac.new(b"whsec_rzp_123", body, hashlib.sha256).hexdigest()
        self.assertTrue(rzp.verify_webhook(body, sig))
        self.assertFalse(rzp.verify_webhook(body, "bad_sig"))

        stripe = StripeAdapter(webhook_secret="whsec_stripe_123")
        ts = "1700000000"
        s_sig = hmac.new(b"whsec_stripe_123", f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
        self.assertTrue(stripe.verify_webhook(body, f"t={ts},v1={s_sig}"))
        self.assertFalse(stripe.verify_webhook(body, f"t={ts},v1=wrong"))


class TestConnectorSDKAndAPI(unittest.TestCase):
    def test_csv_ingester_and_insights(self) -> None:
        amazon_csv = (
            "amazon-order-id,purchase-date,item-price,commission,refund,sku,product-name,quantity,order-status,buyer-email\n"
            "AMZ-1,2026-12-01,1000,250,0,SKU-JKT,Winter Jacket,1,completed,buyer1@example.com\n"
            "AMZ-2,2026-12-02,1000,250,200,SKU-JKT,Winter Jacket,1,refunded,buyer2@example.com\n"
        )
        template, orders = normalize_sales_csv(amazon_csv, tenant_salt="org-xyz", currency="INR")
        self.assertEqual(template, "amazon")
        self.assertEqual(len(orders), 2)
        self.assertNotIn("buyer1@example.com", orders[0].customer_token)
        engine = CommerceInsightEngine()
        kpis = engine.compute_kpis(orders)
        self.assertEqual(kpis["total_orders"], 2)
        self.assertEqual(kpis["gross_revenue"], 2000.0)
        suggestions = engine.generate_suggestions(kpis)
        self.assertTrue(len(suggestions) >= 1)

    def test_end_to_end_fastapi_flow(self) -> None:
        from fastapi.testclient import TestClient
        from app.core.state import reset_state_for_tests
        from app.main import app

        state = reset_state_for_tests()
        state.razorpay.webhook_secret = "test_rzp_secret"
        client = TestClient(app)

        # 1. Health check & security headers
        h = client.get("/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.headers["X-Content-Type-Options"], "nosniff")

        # 2. Signup -> creates org, trial license, $2 wallet credit, rotating refresh cookie
        s = client.post(
            "/v1/auth/signup",
            json={
                "email": "owner@shop.in",
                "password": "StrongPassword#2026",
                "full_name": "Shop Owner",
                "org_name": "Apex Retail",
                "country": "IN",
                "currency": "INR",
            },
        )
        self.assertEqual(s.status_code, 201)
        data = s.json()
        headers = {"Authorization": f"Bearer {data['access_token']}"}
        org_id = data["org"]["id"]

        # 3. Upload Amazon CSV (pseudonymizes buyer PII)
        csv_bytes = (
            "amazon-order-id,purchase-date,item-price,commission,refund,sku,product-name,quantity,order-status,buyer-email\n"
            "AMZ-10,2026-12-01,2000,500,0,SHOE-1,Running Shoe,1,completed,secretbuyer@test.com\n"
        ).encode("utf-8")
        up = client.post("/v1/datasources/upload-csv", headers=headers, files={"file": ("amazon.csv", csv_bytes, "text/csv")})
        self.assertEqual(up.status_code, 201)
        self.assertEqual(up.json()["detected_template"], "amazon")

        # 4. Dashboard summary returns instant KPIs
        dash = client.get("/v1/datasources/dashboard/summary", headers=headers)
        self.assertEqual(dash.status_code, 200)
        self.assertEqual(dash.json()["kpis"]["gross_revenue"], 2000.0)

        # 5. Zero-Trust Firewall blocks DROP TABLE & PII column queries
        blocked = client.post("/v1/ai/ask", headers=headers, json={"question": "drop", "sql_draft": "DROP TABLE unified_orders"})
        self.assertEqual(blocked.status_code, 400)
        self.assertIn("Firewall", blocked.json()["detail"])

        # 6. Blind Mode guarantees LLM never sees data values
        blind = client.post("/v1/ai/ask", headers=headers, json={"question": "How are sales?", "privacy_mode_override": "blind"})
        self.assertEqual(blind.status_code, 200)
        self.assertFalse(blind.json()["llm_saw_raw_rows"])
        self.assertFalse(blind.json()["llm_saw_aggregates"])

        # 7. RAG ingests doc with PII stripped & RBAC pre-filtering works
        ing = client.post(
            "/v1/ai/rag/ingest",
            headers=headers,
            json={
                "source_name": "return_policy.txt",
                "content": "Returns accepted within 15 days. Escalate to manager@shop.in.",
                "allowed_roles": ["owner"],
            },
        )
        self.assertEqual(ing.status_code, 200)
        self.assertEqual(ing.json()["pii_entities_redacted"], 1)
        srch = client.post("/v1/ai/rag/search", headers=headers, json={"query": "return days"})
        self.assertEqual(srch.status_code, 200)
        self.assertNotIn("manager@shop.in", srch.json()["hits"][0]["content_redacted"])

        # 8. BYO-LLM key saved encrypted (never echoed back)
        llm_save = client.put(
            "/v1/workspace/llm-config",
            headers=headers,
            json={"mode": "byo_key", "provider": "openai", "model_name": "gpt-4o-mini", "api_key": "sk-proj-secret12345"},
        )
        self.assertEqual(llm_save.status_code, 200)
        self.assertTrue(llm_save.json()["has_encrypted_key"])
        self.assertNotIn("sk-proj-secret12345", json.dumps(llm_save.json()))

        # 9. Razorpay checkout + signed idempotent webhook upgrades license to PRO
        chk = client.post(
            "/v1/billing/checkout",
            headers=headers,
            json={"gateway": "razorpay", "purpose": "license", "plan_tier": "pro", "currency": "INR"},
        )
        self.assertEqual(chk.status_code, 201)
        order_id = chk.json()["gateway_order_id"]
        wh_body = json.dumps({"payload": {"payment": {"entity": {"order_id": order_id}}}}).encode("utf-8")
        sig = hmac.new(b"test_rzp_secret", wh_body, hashlib.sha256).hexdigest()
        wh1 = client.post("/v1/billing/webhooks/razorpay", content=wh_body, headers={"X-Razorpay-Signature": sig})
        wh2 = client.post("/v1/billing/webhooks/razorpay", content=wh_body, headers={"X-Razorpay-Signature": sig})
        self.assertEqual(wh1.status_code, 200)
        self.assertFalse(wh1.json()["duplicate"])
        self.assertTrue(wh2.json()["duplicate"])
        ov = client.get("/v1/billing/overview", headers=headers)
        self.assertEqual(ov.json()["license"]["plan_tier"], "pro")

        # 10. Single-button isolated AutoML job dispatch
        ml = client.post("/v1/automl/jobs", headers=headers, json={"target_column": "net_profit_est", "task_type": "regression"})
        self.assertEqual(ml.status_code, 202)
        self.assertEqual(ml.json()["worker_queue"], "automl_worker")

        # 11. Audit logs recorded with zero secrets
        aud = client.get("/v1/workspace/audit-logs", headers=headers)
        self.assertEqual(aud.status_code, 200)
        self.assertGreaterEqual(len(aud.json()["logs"]), 5)
        self.assertNotIn("StrongPassword#2026", json.dumps(aud.json()))
        self.assertNotIn("sk-proj-secret12345", json.dumps(aud.json()))

        # Confirm org isolation
        self.assertIn(org_id, state.orders_olap)

        # 12. PDF GST/VAT Invoice generation
        inv = client.get(f"/v1/billing/invoices/{order_id}", headers=headers)
        self.assertEqual(inv.status_code, 200)
        self.assertEqual(inv.headers["content-type"], "application/pdf")
        self.assertTrue(inv.content.startswith(b"%PDF-1.4"))

        # 13. Data Studio CSV profiling & PII-column stripping (zero LLM exposure)
        dirty_csv = (
            "order_id,customer_email,amount,status\n"
            "1,a@b.com,100,paid\n"
            "1,a@b.com,100,paid\n"
            "2,c@d.com,,paid\n"
        ).encode("utf-8")
        prof = client.post("/v1/data-studio/profile", headers=headers, files={"file": ("dirty.csv", dirty_csv, "text/csv")})
        self.assertEqual(prof.status_code, 200)
        self.assertEqual(prof.json()["duplicate_rows"], 1)
        self.assertFalse(prof.json()["llm_exposed"])

        cleaned = client.post(
            "/v1/data-studio/clean",
            headers=headers,
            files={"file": ("dirty.csv", dirty_csv, "text/csv")},
            data={"drop_duplicates": "true", "missing_strategy": "fill_median_mode", "drop_pii_columns": "true"},
        )
        self.assertEqual(cleaned.status_code, 200)
        self.assertNotIn(b"customer_email", cleaned.content)
        self.assertEqual(cleaned.headers["X-LLM-Exposed"], "false")

        # 14. Shopify connector HMAC webhook ingestion (pseudonymizes buyer email)
        import base64
        reg = client.post(
            "/v1/connectors",
            headers=headers,
            json={
                "platform": "shopify",
                "name": "Main Shopify",
                "store_domain_or_region": "demo.myshopify.com",
                "api_key_or_client_id": "shpat_client",
                "api_secret_or_token": "shpat_secret_12345",
                "webhook_secret": "sh_wh_secret",
            },
        )
        self.assertEqual(reg.status_code, 201)
        conn_id = reg.json()["id"]
        sh_body = json.dumps({
            "id": 999,
            "name": "#1001",
            "created_at": "2026-12-20T10:00:00Z",
            "currency": "INR",
            "email": "shopper@example.com",
            "total_price": "1500.00",
            "line_items": [{"sku": "CAP-1", "title": "Cap", "quantity": 2}],
        }).encode("utf-8")
        sh_sig = base64.b64encode(hmac.new(b"sh_wh_secret", sh_body, hashlib.sha256).digest()).decode("ascii")
        wh_sh = client.post(
            f"/v1/connectors/webhooks/shopify/{org_id}/{conn_id}",
            content=sh_body,
            headers={"X-Shopify-Hmac-Sha256": sh_sig},
        )
        self.assertEqual(wh_sh.status_code, 200)
        self.assertTrue(wh_sh.json()["pii_hashed"])

        # 15. Readiness & Prometheus /metrics
        rdy = client.get("/ready")
        self.assertEqual(rdy.status_code, 200)
        self.assertEqual(rdy.json()["status"], "ready")
        met = client.get("/metrics")
        self.assertEqual(met.status_code, 200)
        self.assertIn("auto_analyst_requests_total", met.text)
        self.assertIn("auto_analyst_firewall_blocks_total", met.text)

        # Clean up test OLAP file (also verifies DPDP/GDPR erasure!)
        self.assertTrue(state.olap_store.delete_tenant_data(org_id))


class TestPhase2Modules(unittest.TestCase):
    def test_persistent_olap_store_and_erasure(self) -> None:
        import tempfile
        from packages.connector_sdk import TenantOLAPStore, UnifiedOrder

        with tempfile.TemporaryDirectory() as tmp:
            store = TenantOLAPStore(base_dir=tmp)
            order = UnifiedOrder(
                order_id_hash="h1",
                channel="amazon",
                order_date="2026-12-01",
                currency="INR",
                gross_amount=1200.0,
                marketplace_fee=180.0,
                sku="BOOK-1",
                product_name="Data Book",
                quantity=1,
                customer_token="ct1",
            )
            self.assertEqual(store.upsert_orders("org-persist", [order]), 1)
            loaded = store.load_orders("org-persist")
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].gross_amount, 1200.0)
            self.assertTrue(store.delete_tenant_data("org-persist"))
            self.assertEqual(store.load_orders("org-persist"), [])

    def test_amazon_spapi_and_woocommerce_dpp_hashing(self) -> None:
        from packages.connector_sdk import AmazonSPAPIConnector, WooCommerceConnector

        amz = AmazonSPAPIConnector("cid", "csec", "rtok")
        out = amz.normalize_orders(
            [{
                "AmazonOrderId": "402-1234567-8901234",
                "PurchaseDate": "2026-12-10T05:00:00Z",
                "OrderTotal": {"Amount": "999.00", "CurrencyCode": "INR"},
                "BuyerInfo": {"BuyerEmail": "amazonbuyer@priv.in"},
                "OrderStatus": "Shipped",
                "SellerSKU": "AMZ-TEST",
            }],
            tenant_salt="t1",
        )
        self.assertEqual(len(out), 1)
        self.assertNotIn("amazonbuyer@priv.in", out[0].customer_token)
        self.assertNotIn("402-1234567-8901234", out[0].order_id_hash)

        woo = WooCommerceConnector("https://shop.example.com", webhook_secret="wc_sec")
        import base64
        body = b'{"id":42}'
        sig = base64.b64encode(hmac.new(b"wc_sec", body, hashlib.sha256).digest()).decode("ascii")
        self.assertTrue(woo.verify_webhook(body, sig))
        self.assertFalse(woo.verify_webhook(body, "invalid"))

    def test_rag_worker_redacts_before_chunking(self) -> None:
        from apps.workers.rag_worker import RAGIngestionWorker

        worker = RAGIngestionWorker(chunk_size=100, overlap=20)
        res = worker.chunk_and_redact(
            "Policy: contact billing@store.in or PAN ABCDE1234F for refunds.",
            org_id="o1",
            workspace_id="w1",
            source_name="sop.txt",
            allowed_roles=["owner"],
        )
        self.assertEqual(res["pii_entities_redacted"], 2)
        self.assertNotIn("billing@store.in", res["chunks"][0]["content_redacted"])
        self.assertNotIn("ABCDE1234F", res["chunks"][0]["content_redacted"])


class TestBatchABCUpgrades(unittest.TestCase):
    def test_totp_2fa_and_csrf_and_demo_and_credit_packs_and_erasure(self) -> None:
        from fastapi.testclient import TestClient
        from packages.security.totp import generate_totp_code
        from app.core.state import reset_state_for_tests
        from app.main import app

        reset_state_for_tests()
        client = TestClient(app)

        s = client.post(
            "/v1/auth/signup",
            json={
                "email": "upgrade@shop.in",
                "password": "StrongPassword#2026",
                "full_name": "Upgrade Owner",
                "org_name": "Nova Commerce",
                "country": "IN",
                "currency": "INR",
            },
        )
        self.assertEqual(s.status_code, 201)
        headers = {"Authorization": f"Bearer {s.json()['access_token']}"}

        # 1. TOTP 2FA enroll & verify
        enr = client.post("/v1/auth/mfa/enroll", headers=headers)
        self.assertEqual(enr.status_code, 200)
        code = generate_totp_code(enr.json()["secret"])
        ver = client.post("/v1/auth/mfa/verify", headers=headers, json={"code": code})
        self.assertEqual(ver.status_code, 200)
        self.assertTrue(ver.json()["mfa_enabled"])

        # 2. CSRF / Origin check rejects evil origin on cookie refresh
        bad_ref = client.post("/v1/auth/refresh", headers={"Origin": "https://evil.attacker"})
        self.assertEqual(bad_ref.status_code, 403)

        # 3. One-click Load Demo Store populates multi-channel KPIs
        demo = client.post("/v1/datasources/load-demo", headers=headers)
        self.assertEqual(demo.status_code, 201)
        self.assertEqual(demo.json()["rows_loaded"], 8)
        self.assertGreaterEqual(len(demo.json()["kpis"]["by_channel"]), 3)

        # 4. Two-stage Semantic DSL auto-generation (no sql_draft needed!)
        ask = client.post("/v1/ai/ask", headers=headers, json={"question": "Compare profit margin by channel"})
        self.assertEqual(ask.status_code, 200)
        self.assertIn("SUM(net_profit_est)", ask.json()["validated_sql"])
        self.assertFalse(ask.json()["llm_saw_raw_rows"])

        # 5. Hybrid Vector + BM25 RRF RAG search
        client.post("/v1/ai/rag/ingest", headers=headers, json={"source_name": "guide.txt", "content": "Refund shipping policy takes five business days."})
        rag = client.post("/v1/ai/rag/search", headers=headers, json={"query": "shipping refund timeline"})
        self.assertEqual(rag.status_code, 200)
        self.assertEqual(rag.json()["hits"][0]["search_mode"], "hybrid_rrf")

        # 6. Explicit INR Credit Pack checkout + sequential invoice + CGST/SGST PDF
        plans = client.get("/v1/billing/plans")
        self.assertIn("pack_inr_2000", plans.json()["credit_packs"])
        chk = client.post("/v1/billing/checkout", headers=headers, json={"gateway": "razorpay", "purpose": "token_topup", "credit_pack_id": "pack_inr_2000"})
        self.assertEqual(chk.status_code, 201)
        self.assertEqual(chk.json()["amount_minor"], 200000)
        inv = client.get(f"/v1/billing/invoices/{chk.json()['gateway_order_id']}", headers=headers)
        self.assertEqual(inv.status_code, 200)
        self.assertIn(b"AA-2026-0001", inv.content)
        self.assertIn(b"CGST", inv.content)

        # 7. Right-to-Erasure wipes OLAP, RAG, schemas & connections cleanly
        wipe = client.delete("/v1/workspace/data", headers=headers)
        self.assertEqual(wipe.status_code, 200)
        self.assertTrue(wipe.json()["ok"])
        self.assertEqual(wipe.json()["rag_chunks_removed"], 1)


if __name__ == "__main__":
    unittest.main()
