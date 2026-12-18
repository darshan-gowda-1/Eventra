# EVENTRA — Production Readiness Assessment

Generated: 2026-12-11

---

## 1. Readiness Verdict: Conditionally Ready (Pending Live PostgreSQL & Container Smoke Verification)

All application hardening, automated unit/API/frontend/E2E verification, production bundle checks, security headers, non-root Docker configurations, and CI/CD pipelines are implemented and verified where local runtimes exist. **Final production sign-off MUST NOT be granted until a Docker/PostgreSQL host executes live migrations and the 10 `postgres`-marked integration & concurrency tests.**

---

## 2. Observability & Health Verification

- **Structured JSON Logging (`app/core/logging.py`)**: Outputs single-line JSON records containing UTC `timestamp`, `level`, `logger`, `message`, and active `request_id`. Verified via `test_json_formatter_produces_structured_payload`.
- **Request Correlation ID (`app/middleware/request_id.py`)**: Propagates inbound `X-Request-Id` or generates `req_<12hex>` IDs across response headers, logs, and unified error envelopes (`request_id`).
- **Safe Exception Logging (`app/exceptions/handlers.py`)**: Unhandled `500` errors log exception class name via `logger.exception` while returning opaque `INTERNAL_SERVER_ERROR` JSON responses without stack traces; `422` errors redact sensitive inputs.
- **Health & Readiness Endpoints (`app/api/health.py`)**:
  - `GET /api/health` -> Liveness check returning `200 OK`.
  - `GET /api/ready` -> Readiness check executing real database `SELECT 1` (`200 OK` connected / `503 Service Unavailable` disconnected).
- **Booking Telemetry Logs (`app/services/booking_service.py`)**: Structured `INFO` logs recorded on booking confirmation, idempotency replay, and cancellation without exposing JWTs, emails, or passwords.

---

## 3. Infrastructure, Deployment & Migration Runbook

### Environment Separation
- **Development (`docker-compose.yml` + `.env`)**: Runs `db` (`postgres:16-alpine` with named persistent volume `eventra_postgres_data`), one-shot `migrate` (`alembic upgrade head`), `backend` (`appuser` non-root on `8000`), and `frontend` (`nginxinc/nginx-unprivileged:1.27-alpine` non-root `USER 101` on `8080`).
- **Production (`docker-compose.yml` + `docker-compose.prod.yml`)**: Enforces fail-closed environment variables (`JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, `CORS_ORIGINS`), disables `db` host port exposure (`ports: !reset []`), enables `APP_ENV=production` (`COOKIE_SECURE=true`, HSTS, OpenAPI docs disabled), runs `uvicorn --workers 2 --no-server-header`, and adds `no-new-privileges:true`.

### Migration Execution
```bash
# Containerized explicit migration (runs automatically before backend starts)
docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm migrate

# Direct backend Alembic execution
cd backend && alembic upgrade head
```

### PostgreSQL Backup & Restore Procedures
```bash
# Logical backup (compressed custom format) from running db container
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "backup_$(date -u +%Y%m%dT%H%M%SZ).dump"

# Restore into target database cleanly
docker compose stop backend
cat backup_YYYYMMDDTHHMMSSZ.dump | docker compose exec -T db pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists
docker compose run --rm migrate
docker compose start backend
```

---

## 4. Verification Status Before Deployment

| Gate | Status | Details |
| :--- | :---: | :--- |
| Backend Static Analysis (`ruff`, `mypy`, `pip check`) | **Passed** | `0` lint/format issues across 75 files, `0` mypy strict errors across 52 source files, `0` dependency conflicts |
| Backend Non-PG Tests (`pytest`) | **Passed** | `79/79` passed (`91%` total coverage, `100%` booking/admin services) |
| Frontend Build, Types, Lint & Tests | **Passed** | `28/28` Vitest passed (`86.46%` coverage), `tsc` & `eslint` & `prettier` clean, Vite build `2.87s`, `0` prod vulnerabilities |
| Full-Stack Playwright E2E (`16` scenarios) | **Passed (Harness)** | `4/4` blocks passed in headless Chrome against Vite + FastAPI E2E harness |
| Live Docker Compose & PostgreSQL 16 Run | **Blocked Locally** | Docker Desktop and PostgreSQL 16 are absent on this Windows host; `10` PostgreSQL tests & live container health checks must run on Docker/CI |

---

## 5. Cloud PaaS Deployment (`render.yaml` & `frontend/vercel.json`)

- **Backend + PostgreSQL 16 (`render.yaml`)**: Blueprint defines managed `eventra-db` (PostgreSQL 16), `eventra-api` (`./backend/Dockerfile`, `preDeployCommand: alembic upgrade head`, `/api/ready` healthcheck, auto-generated `JWT_SECRET_KEY`), and `eventra-web` (with `/api/*` rewrite for same-origin `HttpOnly` cookies).
- **Database URL & CORS Normalization (`app/core/config.py`)**: Automatically rewrites `postgres://` and `postgresql://` connection strings from PaaS providers to `postgresql+psycopg://` (psycopg v3) and accepts comma-separated or JSON array `CORS_ORIGINS`.
- **Optional Vercel Frontend (`frontend/vercel.json`)**: Configures SPA fallback and `/api/(.*)` rewrite to the backend host so `HttpOnly; SameSite=Lax; Secure` refresh cookies remain first-party. Update `destination` in `frontend/vercel.json` and `CORS_ORIGINS` on the backend to match your live domain.
