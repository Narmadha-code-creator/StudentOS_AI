# Security, Privacy & DPDP Considerations

- **JWT Verification:** FastAPI cryptographically verifies Supabase JWTs via the project's asymmetric JWKS endpoint (`/.well-known/jwks.json`). Unverified decoding is never performed. Legacy `HS256` is rejected unless `SUPABASE_JWT_SECRET` is explicitly configured.
- **Ownership & IDOR Prevention:** Every user-owned query filters strictly by `user_id == authenticated_user.id`. On PostgreSQL, `set_request_rls_context()` also executes `SET LOCAL request.jwt.claims` inside the request transaction so pooled connections never leak identity.
- **RLS:** `supabase/migrations/0001_studentos_schema_rls_storage.sql` enables Row Level Security on all user-owned tables and restricts `test_cases` to `is_hidden = false`.
- **No Code Execution in API Process:** Student code runs exclusively through isolated remote sandboxes (`OnlineCompiler.io` or `Judge0 CE`).
- **Hidden Test Isolation:** Hidden test inputs and expected outputs are stripped from all API responses.
- **Secrets Hygiene:** No secret/service-role keys are placed in `VITE_*` variables or committed `.env` files.
- **Upload Safety:** Extensions, magic bytes, file sizes, and randomized `<user_uuid>/<hex>.<ext>` object keys are enforced.
- **Prompt Injection Defense:** PDF text excerpts in RAG prompts are explicitly marked as untrusted reference data.
- **DPDP Act Readiness:** Includes `GET /api/v1/account/export` (JSON data export), `DELETE /api/v1/account` (app data removal), and `consent_records` table. Legal review is still required before production launch, especially for users under 18 (verifiable parental consent requirements under India's DPDP Act).
