# EVENTRA Backend Test & Quality Report

Generated: 2026-12-11
Historical Phase 9 results follow. Phase 11 re-verification on 2026-12-12: non-PostgreSQL pytest **87 passed, 4 deselected**; Ruff lint/format passed (77 files formatted); mypy passed (53 files); pip check clean; pip-audit found no known vulnerabilities in installed dependencies (local editable package excluded). PostgreSQL-specific tests remain blocked because localhost:5432 refused connection. See `reports/phase-review.md` for the current completion decision. Coverage was not regenerated for this re-run.
Scope: FastAPI modular monolith (`backend/app/`) — Unit, Service, Schema, API Integration, Security, RBAC, Concurrency, and PostgreSQL Integration Suites

---

## 1. Execution Summary

| Check / Suite | Command | Executed | Passed | Failed | Deselected / Blocked | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| Non-PostgreSQL Pytest Suite | `.venv\Scripts\python.exe -m pytest -m "not postgres" --ignore=tests/integration/test_postgres_schema_and_constraints.py --cov=app --cov-report=term-missing` | Yes | 80 | 0 | 2 deselected (`-m "not postgres"`) + 8 ignored (`test_postgres_schema_and_constraints.py`) | Covers unit, schema, security headers/CSRF, rate-limit, RBAC, rollback, API, and Barrier thread concurrency |
| Live PostgreSQL Integration & Concurrency Suite | `tests/integration/test_postgres_schema_and_constraints.py`, `test_events_postgres.py`, `test_bookings_postgres.py` | **No (Blocked locally)** | — | — | **10 collected tests unexecuted locally** | Port `127.0.0.1:5432` refused connection; Docker Desktop & PostgreSQL are not installed on this Windows host |
| Static Linter (`ruff check`) | `.venv\Scripts\python.exe -m ruff check app tests migrations` | Yes | Clean | 0 | — | All checks passed |
| Formatting Check (`ruff format --check`) | `.venv\Scripts\python.exe -m ruff format --check app tests migrations` | Yes | 75 files | 0 | — | Strictly formatted |
| Static Type Check (`mypy app`) | `.venv\Scripts\python.exe -m mypy app` | Yes | 52 files | 0 | — | Strict mode (`strict = true`, `pydantic.mypy`) |
| Dependency Integrity (`pip check`) | `.venv\Scripts\python.exe -m pip check` | Yes | Clean | 0 | — | No broken package requirements found |

---

## 2. Suite Breakdown (80 Executed Tests Passed)

- **Configuration, Health & Readiness** (`tests/unit/test_config_and_logging.py`, `tests/unit/test_database_health.py`, `tests/integration/test_health_endpoints.py`): Env config loading, structured JSON logging, `/api/health`, `/api/ready` (`200` connected and `503` unavailable).
- **Models, Naming Conventions, Transactions & Seed Safety** (`tests/unit/test_models_and_transactions.py`): Constraint naming conventions, `Decimal`/`TIMESTAMPTZ` column mappings, normalization, `transaction_scope` commit/rollback, Argon2 seed hashing, production seed guard.
- **Security, Rate Limiting & Auth API** (`tests/unit/test_security_and_rate_limit.py`, `tests/integration/test_auth_api.py`): Registration email normalization, duplicate `409`, weak password policies, blocked public `ADMIN` role assignment (`extra="forbid"`), Argon2id password verification, timing-safe login errors, JWT signature & expiry enforcement, `HttpOnly` refresh cookie rotation & replay-revocation detection, sliding-window IP rate limiting, secret-free logging.
- **Event Management API & Schemas** (`tests/unit/test_event_schemas.py`, `tests/integration/test_events_api.py`): Auth-required reads, Admin-only mutations (`403` for customers), uppercase event code uniqueness (`409`), UTC date range enforcement, multi-criteria `/api/events/search` + sorting + pagination, partial `PUT` field preservation, committed-seat reduction guard (`INVALID_SEAT_REDUCTION`), `add-seats`, and safe deletion (`409 EVENT_HAS_BOOKINGS`).
- **Booking Engine, Idempotency & Concurrency** (`tests/unit/test_booking_schemas.py`, `tests/integration/test_bookings_api.py`, `tests/unit/test_service_edge_cases_and_concurrency.py`): Strict integer quantity checks (rejecting `0`, negative, floats, booleans, strings, `None` with `422`), past-event/sold-out/nonexistent-event rejection, `unit_price` & `total_price` snapshot persistence across later price changes, `Idempotency-Key` replay & payload mismatch (`409 IDEMPOTENCY_KEY_CONFLICT`), `IntegrityError` race recovery, simulated DB rollback verification, ownership-protected cancellation before event start, double-cancel prevention, atomic seat restoration, and 10-thread `Barrier` mutual-exclusion race simulation (`1` confirmed / `9` `INSUFFICIENT_SEATS`, `available_seats == 0`).
- **Admin Studio API** (`tests/integration/test_admin_api.py`): `401`/`403` rejection, real revenue/trend/top-event aggregations, booking & audit log filtering/pagination.

---

## 3. Unexecuted Live PostgreSQL Tests & Known Limitations

The following **10 collected integration tests** require a running PostgreSQL 16 instance (configured in `.github/workflows/ci.yml` with `postgres:16-alpine` and `docker-compose.yml`, not installed on this local host):
1. `tests/integration/test_postgres_schema_and_constraints.py` (8 tests): Unique email, unique event code, capacity `CHECK` constraints, negative price rejection, invalid ticket quantity `CHECK`, FK `ON DELETE RESTRICT`, booking price snapshot preservation, DB transaction rollback.
2. `tests/integration/test_events_postgres.py` (1 test): End-to-end event CRUD, search, `add-seats`, and `409` delete policy against PostgreSQL.
3. `tests/integration/test_bookings_postgres.py` (1 test): Multi-session PostgreSQL `SELECT ... FOR UPDATE` + `Barrier` concurrent final-seat booking test.

Also note SQLAlchemy PostgreSQL repository modules (`app/repositories/*_repo.py`) show `29%`–`78%` line coverage in the non-Postgres run because their SQL queries execute against PostgreSQL rather than in-memory Protocol doubles. Run `docker compose up -d db && alembic upgrade head && pytest` in Docker/CI to verify all 85 backend tests against PostgreSQL 16.
