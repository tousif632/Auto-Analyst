# Auto Analyst Security Whitepaper
**Zero-Trust AI Analytics: How Your Database Credentials & Raw Customer Data Never Touch an LLM**

## 1. The Problem With Traditional "Chat With Your Database" Tools
Most AI analytics tools pass database connection strings directly to LLM chains (e.g., `SQLDatabaseChain`) and send raw sample rows (`SELECT * LIMIT 10`) into third-party AI APIs. That exposes:
- Write/admin database privileges to prompt injection
- Customer emails, phones, PAN/Aadhaar, and order details to external clouds
- Unbounded queries that can crash production databases

## 2. Our Zero-Trust Guarantee
1. **No Direct DB Access:** All credentials are envelope-encrypted (`AES-256-GCM`, unique per-record DEK) and never leave the Query Execution Proxy.
2. **Read-Only Enforcement:** SQL connectors verify non-superuser, read-only database roles at onboarding, enforce SSL/TLS, `statement_timeout=5000ms`, and tiny pools (`pool_size=2`).
3. **Three Privacy Modes:**
   - **Blind Mode:** External LLM sees schema metadata only; query results stream **Proxy → Browser directly**.
   - **Aggregate-Only Mode:** External LLM sees only PII-scrubbed KPI aggregates (`SUM`, `AVG`, `COUNT`).
   - **Air-Gapped Local Mode:** 100% local inference via Ollama inside an isolated Docker network (`internal: true`).
4. **AST Firewall (`sqlglot` + deterministic rules):** Allows single read-only `SELECT`/`WITH` statements only; blocks DML/DDL, stacked `;` queries, SQL comments, `SELECT *`, system catalogs, dangerous functions, and PII-tagged columns; enforces `LIMIT` and `org_id` tenant scoping.
5. **Tenant Isolation:** PostgreSQL **Row-Level Security (RLS)** on every control-plane table, isolated per-tenant OLAP database files (`tenant_{org_id}.duckdb`), and hard pre-filtered RAG namespaces.
6. **Zero Data in Logs:** Structured JSON logger strips secrets, tokens, emails, phones, PAN, Aadhaar, GSTIN, UPI, and card numbers automatically.
