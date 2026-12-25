# Amazon SP-API Data Protection Policy (DPP) Alignment

This document outlines how Auto Analyst Platform aligns with Amazon Selling Partner API Data Protection Policy requirements before production SP-API access is requested.

## Controls Implemented in Code
- **Pseudonymization at Ingest:** `AmazonSPAPIConnector.normalize_orders()` hashes `AmazonOrderId` and `BuyerEmail` via salted per-tenant SHA-256 immediately before storage. Raw buyer PII is never written to OLAP or RAG vector stores.
- **Encryption in Transit & at Rest:** TLS 1.2+/1.3 for all outbound SP-API / LWA token exchanges; AES-256-GCM envelope encryption for LWA client secrets & refresh tokens bound to `org_id` AAD.
- **No Unauthorized Third-Party Sharing:** External LLMs never receive raw Amazon buyer records (Blind / Aggregate-Only privacy enforcement).
- **Access Control & Auditability:** RBAC (`owner`/`admin` only for connector management), MFA-capable identity layer, immutable zero-PII audit logs.
- **Retention & Right to Erasure:** `TenantOLAPStore.delete_tenant_data(org_id)` wipes per-tenant OLAP files cleanly upon disconnection or DPDP/GDPR erasure request.
- **Incident Response:** Rotate compromised keys in KMS/Vault immediately, revoke affected sessions via refresh-token family revocation, notify affected merchants within 24 hours.
