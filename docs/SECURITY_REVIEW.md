# EVENTRA — Security Review

Generated: 2026-12-12
Scope: Authentication, Authorization, Input Validation, Cookie/CSRF Controls, Headers, Secrets Hygiene, Dependencies & Database Permissions

---

## 1. Security Control Matrix

| Control Area | Implementation | Verification Evidence |
| :--- | :--- | :--- |
| **Password Storage** | Argon2id (`pwdlib[argon2]`) with per-user salts; constant-time `verify_dummy_password` on unknown accounts (`app/core/security.py`, `app/services/auth_service.py`) | `test_password_hash_is_never_plaintext`, `test_login_incorrect_password_matches_unknown_email_error` |
| **JWT Signing & Expiry** | `HS256` signed with env-configured `JWT_SECRET_KEY`; explicit `exp`, `sub`, `role` claims; production validator rejects fallback/weak secrets `< 32` bytes (`app/core/config.py`) | `test_access_token_roundtrip_and_expiry`, `test_access_token_rejects_invalid_signature`, `test_production_settings_rejects_default_jwt_secret` |
| **Token Storage & Refresh Rotation** | Access token stored in React memory; the public auth response excludes the raw refresh token, which is sent only as an `HttpOnly`, `SameSite=Lax`, production `Secure` cookie at `path=/api/auth`. The service keeps its raw token internal while persisting only its SHA-256 digest. | `test_login_success_and_stores_hashed_refresh_token`, `test_refresh_rotation_and_revoked_refresh_token_rejection`, `test_login_sets_httponly_refresh_cookie_and_refresh_logout_use_cookie` |
| **CSRF Defense** | `SameSite=Lax` cookie attribute + `_verify_cookie_csrf_origin` FastAPI dependency verifying `Origin`/`Referer` strictly against `CORS_ORIGINS` in production (plus loopback `Host` in dev/test) on `/api/auth/refresh` and `/api/auth/logout` | `test_cookie_auth_endpoints_block_untrusted_cross_site_origin`, `test_production_csrf_rejects_spoofed_forwarded_host_bypass` (`403 CSRF_ORIGIN_MISMATCH`) |
| **Authorization & Privilege Escalation** | Public registration always assigns `CUSTOMER` and rejects a client-supplied role. Administrator creation uses the validated operator bootstrap command; `require_admin` enforces roles server-side. | `test_public_registration_cannot_assign_admin_role`, `test_admin_emails_environment_does_not_promote_public_registration`, bootstrap tests, RBAC API tests |
| **Input Validation & SQL Injection** | Strict Pydantic v2 schemas (`StrictInt` rejecting bool/float for ticket count, `EmailStr`, `Decimal` >= 0); SQLAlchemy 2 parameterized statements throughout | `test_book_event_request_rejects_invalid_quantities`, `test_event_create_rejects_naive_timestamps_and_invalid_price_or_capacity` |
| **CORS** | Explicit `allow_methods` (`GET, POST, PUT, DELETE, OPTIONS`) & `allow_headers` (`Authorization, Content-Type, Idempotency-Key, X-Request-Id, X-Requested-With`); wildcard `"*"` rejected when `APP_ENV=production` | `test_production_rejects_wildcard_cors_origin` |
| **HTTP Security Headers** | Backend `SecurityHeadersMiddleware` sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` on `/auth`, `/bookings`, `/admin`, and `Strict-Transport-Security` in production. Nginx adds `Content-Security-Policy` and disables `server_tokens`. OpenAPI `/docs` & `/openapi.json` disabled in production. | `test_api_responses_include_security_headers_and_no_store_on_auth`, `test_production_app_enables_hsts_and_disables_public_docs` |
| **Rate Limiting** | Thread-safe `SlidingWindowRateLimiter` on `/api/auth/{register,login,refresh}` honoring `X-Forwarded-For` (`app/core/rate_limit.py`) | `test_auth_endpoints_enforce_rate_limiting` |
| **Sensitive Logging** | `audit_logs` & structured JSON logs exclude passwords, hashes, bearer tokens, and cookies; `RequestValidationError` handler strips input echoes for sensitive field names (`password`, `token`, `refresh_token`, `access_token`) | `test_auth_logs_never_contain_passwords_or_tokens` |
| **Secret Exposure Checks** | Verified `git ls-files ".env" ".env.*" "*.pem" "*.key"` returns only `.env.example`; scanned `frontend/dist/assets/*.js` (`0` matches); scanned Git commit history for key/secret prefixes (`0` matches) | Command verification in Phase 10 |
| **Dependency Vulnerabilities** | Frontend full `npm audit`: **0 vulnerabilities**. Backend `pip-audit`: **no known vulnerabilities** in installed dependencies after upgrading pytest to 9.2.0 (local editable package excluded); `pip check`: no broken requirements. | Phase 11 verification, 2026-12-12 |

---

## 2. Database Least-Privilege Recommendation (Production PostgreSQL)

- Development Compose initializes `POSTGRES_USER=eventra` as owner for convenience during Alembic schema creation.
- **For production deployment**, create separate roles:
  1. **Migration Role (`eventra_migrator`)**: owns schema/tables and runs `alembic upgrade head` in CI/init container only.
  2. **Runtime Application Role (`eventra_app`)**: `NOSUPERUSER NOCREATEDB NOCREATEROLE`, granted strictly `SELECT, INSERT, UPDATE, DELETE` on application tables (plus `USAGE` on schema), preventing runtime DDL (`DROP`, `ALTER`) even if an application compromise occurs.

---

## 3. Unresolved Security Risks & Caveats

1. **In-Process Rate Limiter**: `SlidingWindowRateLimiter` is stored in Python process memory; if horizontally scaled beyond 1 API container/worker, share rate-limit counters in Redis or enforce limits at the ingress/API gateway.
2. **Container Image CVE Scanning**: Not executed locally (requires Trivy/Docker daemon); wired into `.github/workflows/ci.yml` for automated execution on CI. Local Python dependency audit passed on installed dependencies, excluding the local editable package.
3. **XSS Defense-in-Depth**: CSP currently allows `'unsafe-inline'` in `style-src` for Framer Motion inline style transforms while disallowing `'unsafe-inline'` in `script-src`.
