# Auto Analyst Platform — Complete Build Log (`done.md`)

**Last Updated:** 2026-12-25  
**Status:** Phases 0–4 + Upgrades (Batches A, B, C) built & verified (**19/19 automated tests + Next.js build passed**)

> This document logs everything built, what was verified, what unwanted/legacy items exist for optional cleanup, and the exact checklist of credentials/accounts **you need to provide** before going live to paying businesses.

---

## 1. Final Structured Architecture

Your original Streamlit prototype at `d:\Auto Analyst\` (`app.py`, `app_pages/*`) was kept **100% untouched** so you can still run demos. The new production, multi-tenant, commercial platform lives cleanly inside `d:\Auto Analyst\platform\`:

```text
d:\Auto Analyst\
├── .github/workflows/ci.yml                  # CI pipeline (backend tests + frontend build)
├── done.md                                   # This master log & launch checklist
├── platform/
│   ├── README.md                             # Platform quickstart & security overview
│   ├── .env.example                          # Clean environment template (NO real secrets)
│   ├── .gitignore
│   ├── docker-compose.yml                    # Cloud SaaS / local dev stack
│   ├── db/
│   │   └── migrations/
│   │       └── 001_init_control_plane.sql    # PostgreSQL 16 + pgvector + RLS on 15 tables
│   ├── packages/
│   │   ├── security/                         # Envelope AES-256-GCM, Argon2id/scrypt, Ed25519 JWT, PII Redactor
│   │   ├── query_firewall/                   # sqlglot AST Firewall, Semantic DSL compiler, Blind/Aggregate policy
│   │   ├── billing_core/                     # Integer micro-USD wallet, Ed25519 license JWT, Razorpay/Stripe adapters
│   │   └── connector_sdk/                    # Read-only SQL, OLAP store (DuckDB/SQLite), Shopify, Amazon SP-API, Woo, CSV mapper
│   ├── apps/
│   │   ├── api/                              # Slim FastAPI backend (zero heavy ML deps!)
│   │   │   ├── Dockerfile
│   │   │   ├── requirements.txt
│   │   │   └── app/
│   │   │       ├── main.py                   # Security headers, rate limiter, /health, /ready, /metrics
│   │   │       ├── core/                     # config, database (RLS tenant_session), logging (zero-PII), security_deps, state
│   │   │       ├── models/control_plane.py   # SQLAlchemy 2.0 async ORM models mirroring SQL migration
│   │   │       ├── schemas/api_schemas.py    # Pydantic v2 schemas
│   │   │       ├── services/                 # llm_gateway, query_broker, rag_service, invoice_service (PDF)
│   │   │       └── routers/                  # auth, workspaces, datasources, connectors, data_studio, query, billing, automl
│   │   ├── workers/                          # Heavy isolated worker containers
│   │   │   ├── Dockerfile
│   │   │   ├── sync_worker.py                # Incremental commerce sync + KPI precompute
│   │   │   ├── rag_worker.py                 # PII-redacted chunking before embedding
│   │   │   └── automl_worker.py              # Optional single-button AutoML worker
│   │   └── web/                              # Next.js 15 SaaS frontend (in-memory JWT, zero localStorage tokens)
│   │       ├── Dockerfile & config files
│   │       └── src/
│   │           ├── lib/api.ts                # Auto-refresh via HttpOnly cookie
│   │           ├── components/AppShell.tsx   # Sidebar + topbar + single "AutoML Studio" button
│   │           └── app/
│   │               ├── page.tsx              # Sales Command Center (KPIs, channels, suggestions)
│   │               ├── login/page.tsx        # Signup / Login
│   │               ├── data-sources/page.tsx # CSV upload + Shopify/Amazon/Woo + Read-Only SQL
│   │               ├── data-studio/page.tsx  # CSV profiling, PII tags & cleaning
│   │               ├── rag/page.tsx          # Tenant-isolated PII-redacted RAG knowledge base
│   │               ├── ask-ai/page.tsx       # Zero-Trust Ask AI chat
│   │               └── settings/page.tsx     # Privacy Mode, BYO-LLM vault, License checkout, Audit logs
│   ├── deploy/
│   │   ├── docker-compose.onprem.yml         # Air-gapped One-Time License Docker bundle (internal network!)
│   │   ├── nginx/nginx.conf                  # Production reverse proxy (SSE buffering off, rate limits)
│   │   ├── monitoring/prometheus.yml         # Scrapes /metrics
│   │   └── loadtest/k6_smoke.js              # <200ms p95 load test script
│   ├── docs/
│   │   ├── security_whitepaper.md            # Sales asset for enterprise/tech buyers
│   │   └── amazon_dpp_policy.md              # Amazon SP-API Data Protection Policy alignment
│   └── tests/
│       └── test_platform.py                  # 18 automated unit & end-to-end integration tests
└── (legacy Streamlit prototype files kept intact)
```

---

## 2. What Has Been Completed (Every Phase)

### Phase 0 — Security Cleanup & Foundation
- Updated root `.gitignore` to block `vector_store/`, `node_modules/`, `.next/`, `platform/data/`, `*.duckdb`, `*.parquet`, `*.sqlite`.
- Created zero-secret `.env.example` and `docker-compose.yml`.
- Built PostgreSQL 16 + `pgvector` schema (`001_init_control_plane.sql`) with **Row-Level Security (`ENABLE` + `FORCE`)** on all 15 tenant tables and append-only `token_ledger`.
- Built SQLAlchemy 2.0 async engine (`app/core/database.py`) with `tenant_session(org_id)` setting `app.current_tenant_id` on every transaction.
- Built zero-PII structured JSON logger (`app/core/logging.py`) that strips secrets, tokens, emails, phones, PAN, Aadhaar, GSTIN, UPI, and card numbers.

### Phase 1 — Auth, Zero-Trust Firewall & Core API
- **Zero-Trust AI Guarantee:**
  - `SQLFirewall` blocks DML/DDL (`DROP`, `DELETE`, `INSERT`, `UPDATE`, `ALTER`, etc.), stacked `;` queries, SQL comments, `SELECT *`, dangerous functions (`pg_sleep`, `dblink`, etc.), system catalogs (`pg_catalog`, `information_schema`), non-allowlisted tables, PII columns (`email`, `password_hash`, `aadhaar`, etc.), missing `org_id` tenant filter, and non-aggregated queries in Aggregate-Only mode; caps excessive `LIMIT`.
  - `SemanticCompiler` converts structured JSON query intent deterministically into parameterized SQL so shop-owner LLMs never write raw SQL.
  - **3 Privacy Modes:** `blind` (LLM sees **0 rows and 0 values** — results go straight to browser), `aggregate_only` (scrubbed KPIs only), `local_airgapped` (Ollama inside isolated Docker network).
- **Auth & RBAC:** Signup, login, Ed25519 `EdDSA` short-lived JWT access tokens (`15 min`, in-memory on web client), SHA-256 hashed rotating refresh cookies with **reuse detection**, active sessions listing, profile update, org team invites, and RBAC (`owner`, `admin`, `analyst`, `viewer`, `billing`).
- **AutoML Isolated:** Heavy ML stack kept out of the main API container; exposed behind a single **"AutoML Studio"** button dispatching async jobs to `automl_worker`.

### Phase 2 — Persistent OLAP, E-Commerce Connectors, RAG v2 & Data Studio
- **Per-Tenant OLAP Store (`TenantOLAPStore`):** Uses **DuckDB** in production (SQLite WAL fallback locally) with separate files per tenant (`tenant_{org_id}.*`) and one-call DPDP/GDPR erasure (`delete_tenant_data`).
- **Commerce Connectors:**
  - `ShopifyConnector` (Admin API + Base64 HMAC-SHA256 webhook verification + buyer email hashing)
  - `AmazonSPAPIConnector` (LWA OAuth2 token exchange + immediate buyer email/order ID pseudonymization per Amazon DPP)
  - `WooCommerceConnector` (REST v3 + HMAC-SHA256 webhook verification + email hashing)
  - `csv_ingester.py` (auto-detects Amazon, Shopify, WooCommerce & Offline POS/Tally CSV exports)
  - `ReadOnlySQLConnector` (keeps Supabase `SAUrl.create()` pooler fix, enforces SSL, `pool_size=2`, `5s` timeout, rejects superuser/write-capable DB users)
- **Data Studio (`/v1/data-studio/profile`, `/clean`):** Deterministic CSV profiling, PII column flagging, duplicate removal, missing value imputation, and auto-dropping PII columns (`X-LLM-Exposed: false`).
- **Tenant RAG (`/v1/ai/rag/ingest`, `/search`):** Mandatory PII redaction **before** chunking & indexing + hard pre-filtering by `org_id`, `workspace_id`, and `allowed_roles`.

### Phase 3 — Monetization, Licensing & Tax Invoices
- **Exact Integer Money (`micro_usd`):** Zero floating-point math for balances (1 USD = 1,000,000 micro-USD).
- **Atomic Reserve → Settle / Refund Ledger:** Prevents concurrent overdrafts; failed LLM calls refund 100%.
- **One-Time Software Licenses:** Ed25519-signed JWTs (`starter`, `pro`, `enterprise`) verifiable **offline** for On-Prem/Desktop customers.
- **Dual Payment Gateways:** `RazorpayAdapter` (India: UPI/Cards/GST) + `StripeAdapter` (Global: Cards/VAT) with constant-time HMAC webhook verification & idempotency dedupe.
- **PDF Invoice Generator (`/v1/billing/invoices/{order_id}`):** Generates valid GST/VAT-ready PDF invoices (`%PDF-1.4`, SAC 998314 classification for INR).
- **BYO-LLM Vault:** Customers attach their own OpenAI/Gemini/Anthropic/Groq/Ollama config (API keys envelope-encrypted with AES-256-GCM bound to `workspace_id` AAD, never echoed back, **0 token fee**).

### Phase 4 — Deployment, Monitoring, CI/CD & Compliance Docs
- Air-gapped On-Prem bundle (`deploy/docker-compose.onprem.yml` with `internal: true` network blocking DB/Redis/Ollama internet egress).
- Production Nginx config (`deploy/nginx/nginx.conf` with SSE `proxy_buffering off` and rate limiting).
- Prometheus `/metrics` & `/ready` endpoints + `deploy/monitoring/prometheus.yml`.
- k6 load test (`deploy/loadtest/k6_smoke.js` targeting `<200ms` p95).
- GitHub Actions CI (`.github/workflows/ci.yml`).
- Enterprise security docs: `platform/docs/security_whitepaper.md` and `platform/docs/amazon_dpp_policy.md`.

---

## 3. Automated Verification Results

Command: `cd "d:\Auto Analyst\platform"; python -m unittest discover -s tests -v`  
Result: **`Ran 19 tests in 6.250s — OK`**

### Upgrades Completed (Batches A, B, C)
- **Batch A (Core Reality Check):**
  - Fixed `apps/api/Dockerfile` worker default (`--workers ${API_WORKERS:-1}`) so in-memory dev mode never splits state across processes.
  - Added `pyarrow>=17.0.0` to `apps/api/requirements.txt`.
  - Added Redis-backed `SlidingWindowRateLimiter` (`app/core/rate_limiter.py`) with safe local fallback.
  - Added PostgreSQL + RLS async repository layer (`app/repositories/pg_repo.py`) with row-locked `FOR UPDATE` credit reservations.
  - Added real **Excel (`.xlsx`/`.xls`)** upload support (`normalize_sales_bytes`).
  - Added explicit INR/USD **`CREDIT_PACKS`** (`₹500 / ₹2,000 / ₹10,000` & `$10 / $50 / $200`), sequential invoice numbering (`AA-2026-0001`), and **CGST/SGST vs IGST** tax breakdown in `invoice_service.py`.
  - Added CSRF/Origin validation on cookie-based `/v1/auth/refresh` and `/v1/auth/logout`.
  - Wired **"Clean & Download CSV"** button in `/data-studio`.
  - Added `pgvector/pgvector:pg16` service container + migration SQL verification to `.github/workflows/ci.yml`.
- **Batch B (AI Power):**
  - Upgraded `rag_service.py` to **Hybrid Dense Cosine Vector + BM25 Keyword Overlap (Reciprocal Rank Fusion — RRF)** with strict tenant & role pre-filtering.
  - Added two-stage **Semantic DSL intent inference** (`_infer_semantic_dsl`) so natural-language questions compile into deterministic parameterized SQL without exposing raw DB access.
  - Added **live Read-Only SQL Proxy execution path** (`connection_id` in `query_broker.py`) decrypting creds in memory, enforcing `SQLFirewall`, and disposing connections immediately.
- **Batch C (Sales Polish & Security):**
  - Added pure-stdlib RFC 6238 **TOTP 2FA** (`packages/security/totp.py`) + `/v1/auth/mfa/enroll` & `/v1/auth/mfa/verify` endpoints + UI in `/settings`.
  - Added one-click **"Load Demo Store"** (`POST /v1/datasources/load-demo` + button on `/`).
  - Added **DPDP/GDPR Right-to-Erasure** endpoint (`DELETE /v1/workspace/data` + UI button in `/settings`).
  - Added pure-SVG **Revenue vs Profit Channel Chart**, **Daily Trend Bar Chart**, **Top SKUs table**, and severity-badged insights on `/`.
  - Added **Team Invite** form, **Credit Pack top-up buttons**, **2FA enrollment UI**, and **Erase Data** button in `/settings`.

All 19 tests passed:
- PII redaction (Email, Phone, PAN, Aadhaar, GSTIN, UPI, SSN, Card, IPv4) & column sensitivity tagging
- AES-256-GCM envelope encryption & cross-tenant AAD tamper rejection
- Strong password hashing & verification
- Ed25519 JWT signing, verification & payload tamper rejection
- SQL Firewall blocking (`DROP`, stacked `;`, comments, `SELECT *`, `email`, `pg_catalog`, `pg_sleep`, non-allowlisted tables, non-aggregated queries, missing `org_id` filter) + `LIMIT` capping
- Semantic DSL parameterized SQL compilation
- Blind Mode zero-data guarantee (`send_to_llm=False`, forbidden schema cols hidden)
- Atomic wallet Reserve/Settle/Refund, overdraft prevention & duplicate webhook rejection
- Exact `micro_usd` markup calculation
- Offline Ed25519 license JWT verification
- Razorpay & Stripe HMAC webhook verification
- Amazon CSV auto-detection, PII pseudonymization & unified KPI/margin suggestions
- End-to-end FastAPI flow: Signup → CSV Upload → Instant Dashboard → Blocked SQL → Blind Mode Ask AI → PII-scrubbed RAG → Encrypted BYO-LLM → Razorpay signed webhook upgrade to PRO (idempotent) → Single-button AutoML dispatch → Zero-secret Audit Logs → PDF Invoice (`%PDF-1.4`) → Data Studio profile/clean → Shopify HMAC webhook → `/ready` & `/metrics`
- Persistent per-tenant OLAP store upsert/load & DPDP/GDPR wipe
- Amazon SP-API DPP buyer hashing & WooCommerce HMAC webhook verification
- Async RAG worker pre-chunk PII redaction

**Pending Local Check:**
- ~~Next.js frontend build~~ → **PASSED!** (`next build` Next.js 15.5.31 compiled cleanly in 12.8s, 0 TypeScript/lint errors, all 10/10 static pages generated, ~111 kB First Load JS).
- **Python compile check:** **48/48 `.py` files** compiled with **0 errors**.
- **Live `uvicorn` HTTP probe:** **16/16 live endpoints passed** (`/health`, `/ready`, `/docs`, `/v1/billing/plans`, `/v1/auth/signup`, `/v1/datasources/upload-csv`, `/v1/datasources/dashboard/summary`, `/v1/data-studio/profile`, `/v1/ai/ask` `DROP TABLE` blocked `400`, `/v1/ai/ask` Blind Mode `saw_raw=False`/`saw_agg=False`, `/v1/ai/rag/ingest` `pii_redacted=2`, `/v1/billing/checkout`, `/v1/billing/invoices/{id}` `%PDF-1.4`, `/v1/automl/jobs` `202`, `/metrics` `auto_analyst_firewall_blocks_total 1`, `/v1/workspace/audit-logs` `7` entries).

---

## 4. Unwanted / Legacy Items Flagged for Cleanup

I did **not** delete these automatically so nothing important is lost—you can safely remove them once you confirm:

| Path | Why It's Unwanted / Optional | Safe Action |
|---|---|---|
| `d:\Auto Analyst\myenv\` | Duplicate second Python virtualenv (alongside `.venv\`), wastes disk space | Safe to delete if you only use `.venv` |
| `d:\Auto Analyst\test_connector.py` | Old prototype dummy test script superseded by `platform/tests/test_platform.py` | Safe to delete |
| `d:\Auto Analyst\vector_store\` | Local prototype ChromaDB files (not used by `platform/`) | Safe to delete after retiring Streamlit demo |
| `d:\Auto Analyst\__pycache__\` | Cached bytecode | Auto-regenerated; safe to delete |
| `d:\Auto Analyst\IMPLEMENTATION.md` | Notes from old Streamlit RAG prototype | Archive or delete once migrated |

---

## 5. What I Need From You Before Going Live

Provide these **in your deployment `.env` / Secret Manager (DO NOT paste secrets in chat)**:

1. **Rotate Existing Keys Immediately**
   - Rotate the Google/Groq/Supabase credentials currently in legacy `d:\Auto Analyst\.env`.
2. **Domain & Hosting**
   - Domain name (e.g., `app.yourbrand.com` & `api.yourbrand.com`)
   - Cloud provider choice (AWS / GCP / DigitalOcean / Railway / Render) — recommend **India Mumbai (`ap-south-1`)** for DPDP compliance.
   - Managed PostgreSQL 16 (`pgvector` enabled) + Redis 7 + Cloudflare R2/S3 bucket credentials.
3. **Cryptographic Keys**
   - Strong 64-hex-char `MASTER_KEK_HEX` (or AWS/GCP KMS Key ARN)
   - Ed25519 keypairs for `JWT_PRIVATE_KEY_B64` / `JWT_PUBLIC_KEY_B64` and `LICENSE_PRIVATE_KEY_B64` / `LICENSE_PUBLIC_KEY_B64` (generate with `packages.security.jwt_tokens.generate_ed25519_keypair_b64()`).
4. **Payment Gateways & Tax Details**
   - **Razorpay:** `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` (plus webhook URL `https://api.yourbrand.com/v1/billing/webhooks/razorpay`).
   - **Stripe (Global):** `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` (webhook URL `/v1/billing/webhooks/stripe`).
   - Your registered company legal name, address, and **GSTIN** (to hardcode into `invoice_service.py` Tax Invoice header).
5. **Built-in AI Provider Keys (Zero Data Retention / Paid Tiers)**
   - `GOOGLE_API_KEY` (and/or `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`) — confirm `LLM_MARKUP_RATIO` (default `0.35` = 35% margin).
6. **Marketplace Developer Approvals (for one-click customer OAuth)**
   - **Shopify Partner App:** Client ID, Client Secret, App Redirect URL.
   - **Amazon SP-API Developer Account:** LWA Client ID/Secret + approved Data Protection Policy (use `platform/docs/amazon_dpp_policy.md` as your starting submission).
   - **Email/SMTP Provider** (Resend / SES / Postmark) for signup verification, password resets, and low-credit alerts.
