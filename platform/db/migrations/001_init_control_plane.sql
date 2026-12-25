-- =============================================================================
-- Auto Analyst Platform — Control Plane Schema (PostgreSQL 16 + pgvector + RLS)
-- Strict Multi-Tenant Isolation via Row-Level Security (RLS)
-- Money / Token balances use BIGINT micro-USD (1 USD = 1,000,000 micro-USD)
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "citext";
CREATE EXTENSION IF NOT EXISTS "vector";

-- Helper to read current tenant set via `SET LOCAL app.current_tenant_id = '...'`
CREATE OR REPLACE FUNCTION current_tenant_id() RETURNS uuid AS $$
    SELECT NULLIF(current_setting('app.current_tenant_id', true), '')::uuid;
$$ LANGUAGE sql STABLE;

-- -----------------------------------------------------------------------------
-- 1. Identity, Organizations & RBAC
-- -----------------------------------------------------------------------------
CREATE TABLE users (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email           citext NOT NULL UNIQUE,
    password_hash   text NOT NULL,
    full_name       text NOT NULL,
    phone           text,
    avatar_url      text,
    timezone        text NOT NULL DEFAULT 'Asia/Kolkata',
    preferred_lang  text NOT NULL DEFAULT 'en',
    mfa_secret_enc  text,
    mfa_enabled     boolean NOT NULL DEFAULT false,
    email_verified  boolean NOT NULL DEFAULT false,
    is_active       boolean NOT NULL DEFAULT true,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    refresh_token_hash  text NOT NULL UNIQUE,
    family_id           uuid NOT NULL,
    device_name         text,
    ip_region           text,
    revoked_at          timestamptz,
    expires_at          timestamptz NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    last_used_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_sessions_user ON sessions(user_id) WHERE revoked_at IS NULL;
CREATE INDEX idx_sessions_family ON sessions(family_id);

CREATE TABLE organizations (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name                    text NOT NULL,
    slug                    citext NOT NULL UNIQUE,
    country                 char(2) NOT NULL DEFAULT 'IN',
    currency                char(3) NOT NULL DEFAULT 'INR',
    gstin_or_tax_id         text,
    default_privacy_mode    text NOT NULL DEFAULT 'aggregate_only'
                            CHECK (default_privacy_mode IN ('blind', 'aggregate_only', 'local_airgapped')),
    automl_enabled          boolean NOT NULL DEFAULT true,
    created_at              timestamptz NOT NULL DEFAULT now(),
    updated_at              timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE org_memberships (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role        text NOT NULL CHECK (role IN ('owner', 'admin', 'analyst', 'viewer', 'billing')),
    status      text NOT NULL DEFAULT 'active' CHECK (status IN ('invited', 'active', 'suspended')),
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, user_id)
);
CREATE INDEX idx_memberships_user ON org_memberships(user_id);

CREATE TABLE workspaces (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id          uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name            text NOT NULL,
    privacy_mode    text NOT NULL DEFAULT 'aggregate_only'
                    CHECK (privacy_mode IN ('blind', 'aggregate_only', 'local_airgapped')),
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_workspaces_org ON workspaces(org_id);

-- -----------------------------------------------------------------------------
-- 2. Licensing, Payments & Double-Entry Token Ledger
-- -----------------------------------------------------------------------------
CREATE TABLE licenses (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              uuid NOT NULL UNIQUE REFERENCES organizations(id) ON DELETE CASCADE,
    plan_tier           text NOT NULL CHECK (plan_tier IN ('trial', 'starter', 'pro', 'enterprise')),
    edition             text NOT NULL DEFAULT 'cloud_saas' CHECK (edition IN ('cloud_saas', 'onprem_docker')),
    max_seats           int NOT NULL DEFAULT 1,
    max_connections     int NOT NULL DEFAULT 2,
    features_json       jsonb NOT NULL DEFAULT '{}'::jsonb,
    signed_license_jwt  text,
    cloud_updates_until timestamptz,
    status              text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'expired', 'revoked')),
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE wallet_accounts (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              uuid NOT NULL UNIQUE REFERENCES organizations(id) ON DELETE CASCADE,
    balance_micro_usd   bigint NOT NULL DEFAULT 0 CHECK (balance_micro_usd >= 0),
    reserved_micro_usd  bigint NOT NULL DEFAULT 0 CHECK (reserved_micro_usd >= 0),
    monthly_hard_cap    bigint,
    low_balance_alert   bigint NOT NULL DEFAULT 1000000, -- $1.00
    updated_at          timestamptz NOT NULL DEFAULT now()
);

-- Append-only ledger: NEVER update or delete rows!
CREATE TABLE token_ledger (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    wallet_id           uuid NOT NULL REFERENCES wallet_accounts(id) ON DELETE CASCADE,
    user_id             uuid REFERENCES users(id),
    entry_type          text NOT NULL CHECK (entry_type IN ('topup', 'reserve', 'settle', 'refund', 'adjustment')),
    amount_micro_usd    bigint NOT NULL,
    provider            text,
    model               text,
    input_tokens        int NOT NULL DEFAULT 0,
    output_tokens       int NOT NULL DEFAULT 0,
    idempotency_key     text NOT NULL UNIQUE,
    metadata_json       jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_token_ledger_org_time ON token_ledger(org_id, created_at DESC);

CREATE TABLE payments (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    gateway             text NOT NULL CHECK (gateway IN ('razorpay', 'stripe')),
    gateway_order_id    text NOT NULL UNIQUE,
    gateway_payment_id  text,
    purpose             text NOT NULL CHECK (purpose IN ('license', 'token_topup', 'maintenance')),
    plan_tier           text,
    amount_minor        bigint NOT NULL,
    tax_amount_minor    bigint NOT NULL DEFAULT 0,
    currency            char(3) NOT NULL,
    status              text NOT NULL DEFAULT 'created' CHECK (status IN ('created', 'paid', 'failed', 'refunded')),
    invoice_pdf_url     text,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE webhook_events (
    gateway_event_id    text PRIMARY KEY,
    gateway             text NOT NULL,
    event_type          text NOT NULL,
    payload_hash        text NOT NULL,
    processed_at        timestamptz NOT NULL DEFAULT now()
);

-- -----------------------------------------------------------------------------
-- 3. AI Provider Configs, Data Connections & Semantic Layer
-- -----------------------------------------------------------------------------
CREATE TABLE llm_provider_configs (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id        uuid NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    mode                text NOT NULL CHECK (mode IN ('builtin', 'byo_key', 'local_ollama')),
    provider            text NOT NULL CHECK (provider IN ('google', 'openai', 'anthropic', 'groq', 'ollama')),
    model_name          text NOT NULL,
    api_key_enc         text, -- Envelope-encrypted DEK+ciphertext JSON (NULL for builtin/ollama)
    base_url            text,
    is_default          boolean NOT NULL DEFAULT false,
    created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE data_connections (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id        uuid NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    name                text NOT NULL,
    connector_type      text NOT NULL CHECK (connector_type IN (
                            'csv_upload', 'shopify', 'amazon_spapi', 'woocommerce',
                            'postgres', 'mysql', 'supabase', 'mongodb', 'redis'
                        )),
    credentials_enc     text, -- Envelope-encrypted secret JSON (NEVER sent to LLM)
    privacy_mode        text NOT NULL DEFAULT 'aggregate_only'
                        CHECK (privacy_mode IN ('blind', 'aggregate_only', 'local_airgapped')),
    read_only_verified  boolean NOT NULL DEFAULT false,
    sync_schedule_cron  text,
    last_synced_at      timestamptz,
    sync_status         text NOT NULL DEFAULT 'idle' CHECK (sync_status IN ('idle', 'syncing', 'ok', 'error')),
    last_error_redacted text,
    created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE semantic_models (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id        uuid NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    connection_id       uuid NOT NULL REFERENCES data_connections(id) ON DELETE CASCADE,
    table_name          text NOT NULL,
    columns_schema_json jsonb NOT NULL, -- [{name, type, pii_tag, description}] — NO sample rows!
    metrics_json        jsonb NOT NULL DEFAULT '[]'::jsonb,
    updated_at          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (connection_id, table_name)
);

CREATE TABLE sync_jobs (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    connection_id       uuid NOT NULL REFERENCES data_connections(id) ON DELETE CASCADE,
    status              text NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    rows_ingested       bigint NOT NULL DEFAULT 0,
    watermark_cursor    text,
    error_redacted      text,
    started_at          timestamptz,
    finished_at         timestamptz,
    created_at          timestamptz NOT NULL DEFAULT now()
);

-- -----------------------------------------------------------------------------
-- 4. Tenant-Isolated RAG Vector Store (pgvector + HNSW)
-- -----------------------------------------------------------------------------
CREATE TABLE rag_documents (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id        uuid NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    source_name         text NOT NULL,
    source_type         text NOT NULL CHECK (source_type IN ('policy_doc', 'catalog', 'schema_meta', 'sales_summary')),
    pii_redacted        boolean NOT NULL DEFAULT true,
    allowed_roles       text[] NOT NULL DEFAULT ARRAY['owner','admin','analyst','viewer'],
    chunk_count         int NOT NULL DEFAULT 0,
    created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE rag_chunks (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id          uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id    uuid NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    document_id     uuid NOT NULL REFERENCES rag_documents(id) ON DELETE CASCADE,
    content_redacted text NOT NULL,
    allowed_roles   text[] NOT NULL DEFAULT ARRAY['owner','admin','analyst','viewer'],
    metadata_json   jsonb NOT NULL DEFAULT '{}'::jsonb,
    embedding       vector(1024),
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_rag_chunks_tenant_ws ON rag_chunks(org_id, workspace_id);
CREATE INDEX idx_rag_chunks_embedding_hnsw ON rag_chunks USING hnsw (embedding vector_cosine_ops);

-- -----------------------------------------------------------------------------
-- 5. Dashboards, Automated Insights & Immutable Audit Logs
-- -----------------------------------------------------------------------------
CREATE TABLE saved_dashboards (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id          uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id    uuid NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    title           text NOT NULL,
    layout_json     jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_by      uuid REFERENCES users(id),
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE daily_insights (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id          uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id    uuid NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    insight_type    text NOT NULL CHECK (insight_type IN ('stockout', 'dead_stock', 'margin_alert', 'revenue_spike', 'anomaly')),
    severity        text NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    title           text NOT NULL,
    summary         text NOT NULL,
    metrics_json    jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at      timestamptz NOT NULL DEFAULT now()
);

-- Zero raw data & zero secrets stored in audit logs!
CREATE TABLE audit_logs (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id          uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id         uuid REFERENCES users(id),
    action          text NOT NULL,
    privacy_mode    text,
    query_hash      text,
    tables_accessed text[] NOT NULL DEFAULT ARRAY[]::text[],
    pii_blocked     boolean NOT NULL DEFAULT false,
    llm_mode        text,
    tokens_used     int NOT NULL DEFAULT 0,
    duration_ms     int NOT NULL DEFAULT 0,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_org_time ON audit_logs(org_id, created_at DESC);

-- -----------------------------------------------------------------------------
-- 6. Enable Row-Level Security (RLS) on All Tenant-Scoped Tables
-- -----------------------------------------------------------------------------
DO $$
DECLARE
    tbl text;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'org_memberships', 'workspaces', 'licenses', 'wallet_accounts',
        'token_ledger', 'payments', 'llm_provider_configs', 'data_connections',
        'semantic_models', 'sync_jobs', 'rag_documents', 'rag_chunks',
        'saved_dashboards', 'daily_insights', 'audit_logs'
    ]
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY;', tbl);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY;', tbl);
        EXECUTE format(
            'CREATE POLICY %I_tenant_isolation ON %I USING (org_id = current_tenant_id()) WITH CHECK (org_id = current_tenant_id());',
            tbl, tbl
        );
    END LOOP;
END $$;
