# EVENTRA — Phase-by-Phase Implementation Roadmap

> **Methodology**: Every implementation phase follows strict **TDD (RED -> GREEN -> REFACTOR)** with frequent, atomic, un-squashed Git commits.

---

## 1. Phase Breakdown

### Phase 0: Engineering Specifications & Governance *(Completed)*
- Author the 7 specification documents in `docs/`.
- Initialize `.planning/`, `AGENTS.md`, `.coderabbit.yaml`, `prd.json`, and `progress.txt`.
- **Exit Gate**: Full requirement traceability across `FR-01`..`FR-20` verified before writing application code.

---

### Phase 1: Infrastructure, Database & CI Foundation
**Scope**: Repository bootstrap, Docker Compose, PostgreSQL 16, Alembic, Ruff/Mypy/Vitest/Playwright toolchains, GitHub Actions CI.
1. Initialize Git repository with `.gitignore`, `.env.example`, `prompts/` directory policy, and `README.md`.
2. Create `backend/pyproject.toml` (FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, `psycopg[binary]`, PyJWT, `pwdlib[argon2]`, Pytest, HTTPX, Ruff, Mypy) and `backend/Dockerfile`.
3. Create `frontend/` Vite + React + TypeScript + Tailwind CSS + ESLint + Vitest + Playwright skeleton and `frontend/Dockerfile`.
4. Create `docker-compose.yml` (`db` PostgreSQL 16 with `pgdata` persistent volume + healthcheck, `backend`, `frontend`).
5. **TDD Cycle**:
   - **RED**: `test_health_endpoint_checks_postgres_connectivity`
   - **GREEN**: Implement `core/config.py`, `core/database.py`, `core/logging.py`, and `routers/health.py`.
   - **REFACTOR**: Clean lifespan context manager and structured JSON logger.
6. Configure `.github/workflows/ci.yml`.
- **Exit Gate**: `docker compose up` starts PostgreSQL + API (`/api/v1/health` returns `200`) + Frontend shell, and CI passes.

---

### Phase 2: Backend Core Security, Users & Auth (`FR-01`, `FR-02`, `FR-03`, `FR-20`)
**Scope**: Argon2id hashing, PyJWT tokens, global error envelope, `users` Alembic migration, Auth API & RBAC dependencies.
1. **RED -> GREEN -> REFACTOR**: `security/password.py` (Argon2id hash/verify) & `security/jwt.py` (encode/decode/expiry).
2. **RED -> GREEN -> REFACTOR**: `exceptions/domain.py` & `exceptions/handlers.py` (unified JSON error envelope).
3. Create `models/enums.py` & `models/user.py` + initial Alembic migration (`0001_create_users`).
4. **RED -> GREEN -> REFACTOR**: `repositories/user_repo.py` & `services/auth_service.py` (case-insensitive email uniqueness, role defaulting to `USER`).
5. **RED -> GREEN -> REFACTOR**: `routers/auth.py` (`register`, `login`, `me`) & `dependencies/auth.py` (`get_current_user`, `require_admin`).
6. Implement `cli/seed_admin.py` for idempotent admin creation via env variables.
- **Exit Gate**: All auth, JWT, password, and RBAC tests pass against PostgreSQL.

---

### Phase 3: Events Module, Search & Seat Addition (`FR-04`–`FR-07`, `FR-10`, `FR-16`)
**Scope**: `events` schema + Alembic migration (`pg_trgm` + constraints), Event CRUD, multi-criteria search, `add_seats`, safe deletion.
1. Create `models/event.py` + Alembic migration (`0002_create_events_and_indexes` with `CHECK` and `UNIQUE` constraints).
2. **RED -> GREEN -> REFACTOR**: `schemas/event.py` (`event_code` uppercase normalization, UTC validation, `Decimal` price validation, search bound validation).
3. **RED -> GREEN -> REFACTOR**: `EventService.create_event` & `POST /api/v1/events` (`ADMIN` only, duplicate `event_code` -> `409`).
4. **RED -> GREEN -> REFACTOR**: `EventRepository.search_events` & `GET /api/v1/events` (upcoming-only default, `name`, `venue`, `category`, `date_from`/`date_to`, `min_price`/`max_price`, pagination).
5. **RED -> GREEN -> REFACTOR**: `EventService.update_event` (`PATCH /events/{id}`), `add_seats` (`POST /events/{id}/seats`), and `delete_event` (`DELETE /events/{id}` blocking on existing bookings).
- **Exit Gate**: All event CRUD, search, RBAC, and constraint tests pass.

---

### Phase 4: Bookings Module, Concurrency & Cancellation (`FR-08`, `FR-09`, `FR-11`–`FR-15`, `FR-17`–`FR-19`)
**Scope**: `bookings` schema + Alembic migration, transactional booking with `SELECT ... FOR UPDATE`, price snapshotting, user booking list, safe cancellation.
1. Create `models/booking.py` + Alembic migration (`0003_create_bookings`).
2. **RED -> GREEN -> REFACTOR**: `schemas/booking.py` (reject `quantity <= 0` or `> 20`).
3. **RED -> GREEN -> REFACTOR**: `BookingService.create_booking` & `POST /api/v1/bookings`:
   - Reject past events (`409`)
   - Row lock event (`FOR UPDATE`), deduct `available_seats`, snapshot `unit_price` & `total_amount` (`Decimal` `ROUND_HALF_UP`).
4. **RED -> GREEN -> REFACTOR**: `BookingService.list_my_bookings` & `get_booking` (`GET /bookings/me`, `GET /bookings/{id}` with ownership check).
5. **RED -> GREEN -> REFACTOR**: `BookingService.cancel_booking` & `POST /bookings/{id}/cancel`:
   - Canonical lock order (`events` -> `bookings`)
   - Ownership check (`403`), duplicate cancellation check (`409`), pre-start check (`409`), seat restoration.
6. **Concurrency Stress Suite (RED -> GREEN)**: Multi-session concurrent `ThreadPoolExecutor` / `asyncio` tests proving zero overselling and seat conservation under contention.
- **Exit Gate**: `pytest --cov=app --cov-fail-under=90` passes with 100% green concurrency suite.

---

### Phase 5: Frontend Foundation, Auth & Event Discovery UI
**Scope**: API client, AuthContext, Layouts, Route Guards, Zod validation, Login/Register, Events Catalog & Search Filters.
1. Build `api/client.ts`, `api/errors.ts`, `types/`, `utils/` (UTC formatting, Decimal currency formatting), and `components/ui/` design system primitives (Tailwind + Framer Motion subtle transitions + Lucide icons).
2. **TDD (Vitest + RTL)**: `AuthContext`, `ProtectedRoute`, `AdminRoute`, `LoginPage`, `RegisterPage`.
3. **TDD (Vitest + RTL)**: `EventSearchFilters`, `EventCard`, `EventsCatalogPage` (debounced multi-criteria URL-synced search + pagination).
- **Exit Gate**: Vitest suite passes for auth, guards, and discovery components.

---

### Phase 6: Frontend Booking Flow, My Bookings & Admin Dashboard
**Scope**: `EventDetailPage` + `BookingForm`, `MyBookingsPage` + `BookingCard` + Cancel modal, Admin Event Create/Edit/Add-Seats/Delete flows.
1. **TDD (Vitest + RTL)**: `BookingForm` (quantity validation, Decimal preview, `409 INSUFFICIENT_SEATS` error recovery, cache invalidation).
2. **TDD (Vitest + RTL)**: `MyBookingsPage` & `BookingCard` (price snapshot display, pre-start & non-cancelled Cancel button gating, confirmation modal).
3. **TDD (Vitest + RTL)**: `AdminEventsPage`, `AdminCreateEventPage`, `AdminEditEventPage`, `AddSeatsModal` (unique code `409` inline mapping, delete-with-bookings error banner).
- **Exit Gate**: Frontend test suite (`>= 85%` coverage) + `tsc --noEmit` + `eslint` pass cleanly.

---

### Phase 7: Playwright E2E, Quality Audit & Final Submission Readiness
**Scope**: End-to-end Playwright verification against full Docker stack, CodeRabbit-style security & code review, documentation verification.
1. Write & execute Playwright E2E specs (`auth.spec.ts`, `events-discovery.spec.ts`, `booking-lifecycle.spec.ts`, `admin-management.spec.ts`).
2. Run CodeRabbit pre-merge checklist: zero lint/type errors, zero dead code/debug prints, verified `.env.example`, verified `prompts/` records.
3. Final verification of all 20 mandatory Incubyte requirements end-to-end.

---

## 2. Git Workflow & AI Audit Policy

### 2.1 TDD Commit Discipline (No Squashing)
Commits must preserve the chronological TDD sequence so reviewers can audit RED -> GREEN -> REFACTOR steps:
- `test(bookings): add failing test rejecting bookings for past events [FR-18]`
- `feat(bookings): enforce starts_at > now_utc check in BookingService [FR-18]`
- `refactor(bookings): extract Clock dependency for deterministic UTC checks`

### 2.2 AI Co-Author Trailer & `prompts/` Policy
- Every AI-assisted commit includes an explicit trailer, for example:
  ```text
  Co-authored-by: Antigravity AI <noreply@antigravity.dev>
  ```
- Genuine AI conversation transcripts/exports used during the assessment are saved verbatim under the root-level `prompts/` directory.
- **Integrity Rule**: Never fabricate, paraphrase-as-verbatim, or backdate chat exports in `prompts/`. Only store authentic, unmodified session records that actually exist.
