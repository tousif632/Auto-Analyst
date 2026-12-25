# Auto Analyst Platform (Production)

Commercial, zero-trust Business Intelligence and RAG Analytics platform built from the approved `production_architecture_plan.md`.

> The existing Streamlit prototype at `d:\Auto Analyst\` (`app.py`, `app_pages/*`) is untouched and remains runnable for demos.

## Key Security Guarantees
- **LLM Never Touches Your Database**: Customer DB credentials live in encrypted secret storage (`AES-256-GCM` envelope encryption / KMS). The LLM receives **schema metadata only** (or anonymized aggregates in Aggregate-Only Mode).
- **Three Privacy Modes**:
  1. `blind` (default for tech teams): Result rows stream **Proxy -> Browser directly**. External LLM never sees a single value.
  2. `aggregate_only` (default for shop owners): External LLM receives only aggregated KPIs for plain-English suggestions — zero PII or customer rows.
  3. `local_airgapped`: Runs on customer-hosted Ollama/vLLM + local embeddings. Zero bytes leave the network.
- **SQL AST Firewall**: Single read-only `SELECT` / `WITH` only, blocks DML/DDL, blocks system catalogs, blocks PII-tagged columns, enforces `LIMIT` and `tenant_id` scoping.
- **Monetization Core**: One-time software license (Ed25519 signed JWT) + atomic double-entry `micro_usd` prepaid token ledger + BYO-LLM mode (0 token charge).

## Monorepo Layout
```text
platform/
├── apps/
│   ├── api/                 # FastAPI backend (Auth, RBAC, Query Broker, RAG, Billing, AutoML dispatch)
│   └── web/                 # Next.js 15 SaaS frontend (Sales Command Center, Data Sources, Ask AI, Settings)
├── packages/
│   ├── security/            # Envelope encryption, Argon2id/scrypt passwords, Ed25519 JWT, PII redactor
│   ├── query_firewall/      # AST firewall, Semantic DSL compiler, privacy policy enforcement
│   ├── billing_core/        # Integer micro-USD ledger, license JWT signer, Razorpay/Stripe adapters
│   └── connector_sdk/       # Read-only SQL validator (Supabase pooler safe), canonical commerce schema, CSV mapper
├── db/
│   └── migrations/          # PostgreSQL 16 + pgvector + Row-Level Security (RLS) SQL
├── tests/                   # Automated unit tests for security, firewall, billing, and commerce ingestion
├── docker-compose.yml       # Local & On-Prem Docker deployment
└── .env.example             # Environment template (NO real secrets)
```

## Quick Start (Docker Compose)
```bash
cp .env.example .env
# Fill in strong secrets in .env (MASTER_KEK_HEX, JWT_PRIVATE_KEY_PEM, DB password, etc.)
docker compose up --build
```
- Web UI: `http://localhost:3000`
- FastAPI Docs: `http://localhost:8000/docs`
- Optional Air-Gapped Local LLM: `docker compose --profile local-ai up -d`

## Running Core Unit Tests Locally
```bash
python -m unittest discover -s tests -v
```

## Important Production Note
Rotate any API keys or database passwords that previously lived in `d:\Auto Analyst\.env` before deploying to production, and store secrets exclusively in KMS / Vault / your cloud provider's secret manager.
