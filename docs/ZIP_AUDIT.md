# EVENTRA — Complete Forensic Project Audit (`ZIP_AUDIT.md`)

**Audit Date:** 2026-12-12  
**Repository:** `c:\Users\Darshan\Pictures\chatgpt EVENTRA` (`https://github.com/darshan-gowda-1/Eventra`, branch `main` at `6e4ba8b`)  
**Assessment Standard:** Incubyte Software Craftsperson Apprenticeship Assessment  
**Audit Scope:** Full forensic inspection of backend modules, database models & migrations, frontend pages & design system, tests & coverage reports, Docker/CI/PaaS configs, documentation, prompts archive, and Git history. No functional code or migrations were altered during this audit.

---

## 1. Existing Architecture Overview

EVENTRA is implemented as a **modular monolith** with clear separation of concerns:

- **Backend (`backend/app/`)**: FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2 / `pydantic-settings` + `psycopg` v3 + `pwdlib[argon2]` + `PyJWT`.
  - `api/` — HTTP routers (`health.py`, `auth.py`, `events.py`, `bookings.py`, `admin.py`), strictly delegating business rules to services.
  - `dependencies/` — Auth/RBAC dependencies (`auth.py`: `get_current_user`, `require_roles`, `require_admin`) and DI factories (`services.py`).
  - `services/` — Transactional domain logic (`auth_service.py`, `event_service.py`, `booking_service.py`, `admin_service.py`).
  - `repositories/` — Protocol-typed SQLAlchemy 2.0 repositories (`user_repo.py`, `refresh_token_repo.py`, `event_repo.py`, `booking_repo.py`, `audit_log_repo.py`, `admin_repo.py`).
  - `models/` — Declarative ORM models with explicit `NAMING_CONVENTION`, DB `CheckConstraint`s, and indexes (`user.py`, `event.py`, `booking.py`, `audit_log.py`, `refresh_token_session.py`, `enums.py`).
  - `schemas/` — Strict Pydantic request/response models (`auth.py`, `event.py`, `booking.py`, `admin.py`, `health.py`, `common.py`).
  - `core/` — Env-driven `Settings` (`config.py`), JSON logging (`logging.py`), Argon2id/JWT helpers (`security.py`), sliding-window IP rate limiter (`rate_limit.py`).
  - `middleware/` & `exceptions/` — `RequestIdMiddleware`, `SecurityHeadersMiddleware`, and unified `{ "error": { code, message, details, request_id, timestamp } }` envelope (`domain.py`, `handlers.py`).
- **Frontend (`frontend/src/`)**: React 18 + TypeScript + Vite + Tailwind CSS + React Router v7 + TanStack Query v5 + React Hook Form + Zod v4 + Lucide Icons.
  - `app/` (`App.tsx`, `providers.tsx`), `layouts/` (`PublicLayout.tsx`, `AdminLayout.tsx`), `components/` (design-system UI, navigation, filters, event cards), `features/` (`auth/`, `admin/`, `bookings/`, `events/`), `hooks/`, `services/`, `lib/` (`apiClient.ts`, `cn.ts`), `styles/` (`tokens.ts`, `index.css`), `types/`, `utils/`.

---

## 2. Implemented Features & API Inventory

All 20 mandatory Incubyte functional requirements are implemented in the backend and wired to the frontend:

| Domain | Method & Path | Auth / RBAC | Purpose | Source File |
| :--- | :--- | :--- | :--- | :--- |
| System | `GET /api/health` | Public | Liveness probe | `backend/app/api/health.py` |
| System | `GET /api/ready` | Public | Live PostgreSQL `SELECT 1` readiness probe | `backend/app/api/health.py` |
| Auth | `POST /api/auth/register` | Public (rate-limited) | Normalized email, Argon2id hash, forces `CUSTOMER` role | `backend/app/api/auth.py` |
| Auth | `POST /api/auth/login` | Public (rate-limited) | Issues short-lived JWT + `HttpOnly` refresh cookie | `backend/app/api/auth.py` |
| Auth | `POST /api/auth/refresh` | Cookie/Body + CSRF Origin | Rotates hashed refresh session, issues new JWT | `backend/app/api/auth.py` |
| Auth | `POST /api/auth/logout` | Cookie/Body + CSRF Origin | Revokes refresh token session & clears cookie | `backend/app/api/auth.py` |
| Auth | `GET /api/auth/me` | Authenticated | Safe current user profile | `backend/app/api/auth.py` |
| Events | `POST /api/events` | `ADMIN` | Create event with unique uppercase `event_code` | `backend/app/api/events.py` |
| Events | `GET /api/events` | Authenticated | List upcoming events (paginated, sorted) | `backend/app/api/events.py` |
| Events | `GET /api/events/search` | Authenticated | Filter by name, venue, category, date range, price range | `backend/app/api/events.py` |
| Events | `GET /api/events/{event_id}` | Authenticated | Event details by UUID | `backend/app/api/events.py` |
| Events | `PUT /api/events/{event_id}` | `ADMIN` | Partial update; protects committed seats (`total >= committed`) | `backend/app/api/events.py` |
| Events | `DELETE /api/events/{event_id}` | `ADMIN` | Deletes only unbooked events (`409` if bookings exist) | `backend/app/api/events.py` |
| Events | `POST /api/events/{event_id}/add-seats` | `ADMIN` | Atomically increments `total_seats` & `available_seats` | `backend/app/api/events.py` |
| Bookings | `POST /api/events/{event_id}/book` | Authenticated | Atomic booking with `SELECT ... FOR UPDATE`, price snapshot, `Idempotency-Key` | `backend/app/api/bookings.py` |
| Bookings | `POST /api/bookings/{booking_id}/cancel` | Authenticated (Owner) | Cancels own booking pre-start, restores seats under canonical `events -> bookings` lock | `backend/app/api/bookings.py` |
| Bookings | `GET /api/bookings/me` | Authenticated | Paginated bookings belonging strictly to caller | `backend/app/api/bookings.py` |
| Admin | `GET /api/admin/analytics` | `ADMIN` | Live DB aggregations, booking trends, top events | `backend/app/api/admin.py` |
| Admin | `GET /api/admin/bookings` | `ADMIN` | Cross-customer booking ledger with search/filter | `backend/app/api/admin.py` |
| Admin | `GET /api/admin/activity` | `ADMIN` | Paginated `audit_logs` timeline | `backend/app/api/admin.py` |

---

## 3. Database Design & Migrations

- **Tables**: `users`, `events`, `bookings`, `audit_logs`, `refresh_token_sessions`.
- **Migrations (`backend/migrations/versions/`)**:
  - `0001_initial_schema.py` — Full schema, enums (`user_role`, `booking_status`), `NUMERIC(10, 2)` money columns, `TIMESTAMPTZ` dates, `CHECK` constraints (`total_seats >= available_seats`, `available_seats >= 0`, `ticket_quantity >= 1`, `total_price = ROUND(unit_price * ticket_quantity, 2)`, cancellation timestamp invariant), and `RESTRICT` foreign keys.
  - `0002_add_booking_idempotency_key.py` — Partial unique index `uq_bookings_user_event_idempotency`.
  - `0003_add_analytics_and_audit_indexes.py` — Analytics date-range & audit action indexes.
- **Neon Verification**: Migrations `0001`–`0003` were successfully applied to Neon project `super-paper-34153250` (`org-empty-moon-17898588`).

---

## 4. Frontend Page Inventory

| Route | Component | Access | Purpose |
| :--- | :--- | :--- | :--- |
| `/` | `DiscoverPage` | Public | Hero search, featured event, category cards, trending & upcoming grids |
| `/events` | `ExploreEventsPage` | Public / Auth-backed data | Full filter/search/sort/pagination event catalog |
| `/events/:eventId` | `EventDetailsPage` | Public / Auth-backed booking | Event specs, seat availability, quantity selector, atomic booking |
| `/login` | `LoginPage` | Guest only | Email/password sign-in |
| `/register` | `RegisterPage` | Guest only | Customer registration |
| `/bookings/confirmation` | `BookingConfirmationPage` | Authenticated | Post-booking confirmation summary & reference |
| `/my-bookings` | `MyBookingsPage` | Authenticated | Upcoming/past/cancelled reservations & cancellation dialog |
| `/tickets` | `TicketWalletPage` | Authenticated | Digital ticket pass view with non-sensitive verification barcode |
| `/account` | `AccountPage` | Authenticated | Profile & session details |
| `/design-system` | `DesignSystemPage` | Public | Component showcase |
| `/unauthorized` | `UnauthorizedPage` | Public | 403 fallback |
| `/admin/dashboard` | `AdminDashboardPage` | `ADMIN` | KPIs, trends chart, top events |
| `/admin/events` | `AdminEventsPage` | `ADMIN` | Event CRUD table, seat addition modal, deletion dialog |
| `/admin/events/new` | `AdminCreateEventPage` | `ADMIN` | Create event form |
| `/admin/events/:eventId/edit` | `AdminEditEventPage` | `ADMIN` | Edit event form |
| `/admin/bookings` | `AdminBookingsPage` | `ADMIN` | Admin bookings table |
| `/admin/analytics` | `AdminAnalyticsPage` | `ADMIN` | Date-bounded analytics |
| `/admin/activity` | `AdminActivityPage` | `ADMIN` | Immutable audit log feed |

---

## 5. Existing Test Coverage & Verification State

From `reports/coverage-summary.md` and latest executed checks:
- **Backend (`pytest`)**: `81 passed` (non-PostgreSQL run, `91%` overall backend coverage, `100%` on `booking_service.py` & `admin_service.py`, `99%` on `auth_service.py` & `event_service.py`), `ruff check .` clean, `ruff format --check .` (`76` files) clean, `mypy app` (`0` errors).
- **Frontend (`vitest`)**: `28/28` tests across 5 test files (`86.89%` coverage of important application logic), `tsc -b --noEmit` clean, `eslint .` clean, `vite build` clean.
- **E2E (`playwright`)**: `4/4` test blocks covering 16 scenarios passed against local Vite + FastAPI harness.
- **Gap**: PostgreSQL-specific integration tests (`test_postgres_schema_and_constraints.py`, `test_events_postgres.py`, `test_bookings_postgres.py`) remain blocked locally due to missing Docker Desktop / local PostgreSQL 16 (executable against a dedicated Neon test branch or CI Postgres 16).

---

## 6. Prioritized Audit Findings

### CRITICAL
1. **Multiple / Conflicting Deployment Architectures (`vercel.json`, `frontend/vercel.json`, `render.yaml`, `backend/vercel_build.py`, `backend/pyproject.toml`)**
   - **Problem**: The repo simultaneously configures Vercel Services (hosting both `frontend/` and `backend/` in `vercel.json`) AND Render Blueprints hosting both `eventra-api` and `eventra-web` (`render.yaml`), while `frontend/vercel.json` lacks the `/api/(.*)` proxy rewrite to Render.
   - **Required Target**: **Vercel (React frontend) + Render (FastAPI Docker backend) + Managed PostgreSQL**.
   - **Recommended Change**:
     - Remove root `vercel.json`, `.vercelignore`, `backend/vercel_build.py`, and `[tool.vercel.scripts]` from `backend/pyproject.toml` (or convert Vercel project `eventra` root directory to `frontend/` with `framework: "vite"`).
     - Update `frontend/vercel.json` to rewrite `/api/(.*)` → `https://<live-render-api>.onrender.com/api/$1` and `/((?!api/).*)` → `/index.html`.
     - Remove the duplicate static `eventra-web` service from `render.yaml`, keeping `eventra-api` (Docker) + `DATABASE_URL` pointing to Managed PostgreSQL (Neon or Render Postgres), with `CORS_ORIGINS` set to the live Vercel frontend origin(s).

2. **Missing Production Administrator Initialization (`backend/app/seed.py`, `backend/app/core/config.py`)**
   - **Problem**: `seed_database()` explicitly raises `RuntimeError` when `APP_ENV=production` and hardcodes development passwords (`AdminPass!2026`). Public `/api/auth/register` strictly creates `CUSTOMER` accounts. There is no safe, non-hardcoded mechanism to initialize an `ADMIN` account in production.
   - **Recommended Change**: Add an env-driven, idempotent production bootstrap command (`backend/app/bootstrap_admin.py` reading `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`, `BOOTSTRAP_ADMIN_FULL_NAME` with policy validation, creating or skipping if an admin already exists without ever logging credentials or hardcoding passwords).

### HIGH
3. **Duplicated `Admin Studio` Item in Public Navbar (`frontend/src/layouts/PublicLayout.tsx` lines 18–19)**
   - **Problem**: Lines 18 and 19 are identical (`...(user?.role === "ADMIN" ? [{ label: "Admin Studio", to: "/admin/dashboard" }] : []),`), rendering two `"Admin Studio"` links in the public navbar and triggering React duplicate-key warnings (`key={item.to}` in `Navbar.tsx`).
   - **Recommended Change**: Remove the duplicate line 19 in `frontend/src/layouts/PublicLayout.tsx` and add a regression assertion in `frontend/tests/`.

4. **Placeholder `images.example.com` URLs in Development Seed (`backend/app/seed.py` lines 62, 76)**
   - **Problem**: `CRAFT-SUMMIT-2026` and `INDIE-NIGHTS-BLR` point to `https://images.example.com/...`, which fail to load in browsers and produce broken image states.
   - **Recommended Change**: Replace with reliable curated photography URLs (or local bundled static assets under `frontend/public/` / `backend` seed assets) and add graceful `onError` image fallback in `EventCard.tsx` and `EventDetailsPage.tsx`.

5. **Flat Visual Design Across Frontend (`frontend/src/pages/DiscoverPage.tsx`, `frontend/src/components/events/EventCard.tsx`, `frontend/src/styles/index.css`)**
   - **Problem**: While tokens (`#0b0d12` midnight, `#f25c3b` coral, `#f5f2eb` ivory) and typography (`Space Grotesk` + `Inter`) are sound, the hero section (`DiscoverPage.tsx` line 83) is a flat `bg-charcoal-900` box, null-image event cards render plain centered ticket icons (`EventCard.tsx` lines 46–48), and surfaces lack layered depth, subtle editorial framing, and visual hierarchy.
   - **Recommended Change**: Elevate hero composition with featured-event spotlight media, subtle radial/editorial surface depth without neon/glassmorphism clutter, crisp `onError` + branded SVG fallback artwork for cards without photos, and refined spacing/typography hierarchy.

6. **Incomplete AI Prompt Archive (`prompts/README.md`)**
   - **Problem**: `prompts/` only contains `README.md` (`176` bytes); the Incubyte assessment requires preserving actual AI conversation exports used to build EVENTRA.
   - **Recommended Change**: Export the unmodified real conversation logs (`transcript.jsonl` / `transcript_full.jsonl` or sanitized raw session exports without fabricated text) into `prompts/` and document their index in `prompts/README.md`.

7. **`README.md` Lacks Mandatory `My AI Usage` Section (`README.md`)**
   - **Problem**: `README.md` covers architecture, Docker Compose, and local commands but omits the required **My AI Usage** reflection section.
   - **Recommended Change**: Add a `## My AI Usage` section to `README.md` detailing which AI tools were used, how architecture/TDD/security were human-reviewed, and linking to `prompts/`.

8. **Vercel Deployment Protection Blocks Public Reviewer Access (`eventra` project on Vercel)**
   - **Problem**: `ssoProtection` on `prj_oPBDs9T5O8W0dMVQlmfkgZsMTr26` is currently `all_except_custom_domains`, gating `https://eventra-dusky-one.vercel.app` behind a Vercel login prompt.
   - **Recommended Change**: Switch `ssoProtection.deploymentType` to `"preview"` so production is publicly accessible to Incubyte reviewers while preview deployments stay protected.

### MEDIUM
9. **Local PostgreSQL Integration Tests Blocked (`backend/tests/integration/test_*_postgres.py`)**
   - **Problem**: `10` PostgreSQL tests (`@pytest.mark.postgres` / schema constraint tests) cannot run against a local Postgres daemon on this host because Docker Desktop & local Postgres 16 are absent.
   - **Recommended Change**: Create an isolated Neon `test` branch (`neon checkout test --create`), run the full PostgreSQL integration + concurrency suite against it, and update `reports/backend-test-report.md` with observed results (never run destructive schema tests on the production Neon branch).

10. **Unrequested Root Node/Neon Artifacts in Working Tree (`neon.ts`, `package.json`, `package-lock.json`, `.gitignore`)**
    - **Problem**: `neon init` generated root `neon.ts`, `package.json`, `package-lock.json` (`@neon/config`, `@neon/env`) and appended `.neon` to `.gitignore`. EVENTRA's backend is Python/FastAPI (`pyproject.toml`) and its frontend lives in `frontend/`.
    - **Recommended Change**: Keep `.neon` / `.env.local` ignored in `.gitignore` and remove unnecessary root `neon.ts`, `package.json`, and `package-lock.json` unless Neon JS branching config is explicitly desired.

11. **Backend `image_url` Lacks URI Scheme Validation (`backend/app/schemas/event.py` lines 56, 81–87)**
    - **Problem**: Frontend Zod (`frontend/src/features/admin/validation.ts` lines 49–58) restricts `image_url` to `http:` / `https:`, whereas backend Pydantic only strips whitespace, allowing `javascript:` or arbitrary schemes via direct API calls.
    - **Recommended Change**: Enforce `http://` or `https://` (or safe `/...` relative paths) in `EventCreateRequest` and `EventUpdateRequest`.

12. **Git First Commit Timestamp Verification (`git log --reverse`)**
    - **Problem**: First commit `b23ecd1` is timestamped `2026-12-11 15:37:30 +0530` (`Darshan Gowda <darshan-gowda-1@users.noreply.github.com>`). Per assessment policy, timestamps must never be rewritten, and the candidate must verify `2026-12-11 15:37:30 +0530` is strictly after receiving the official Incubyte assessment email.
    - **Recommended Change**: Candidate verification only; do **not** alter Git commit timestamps.

### LOW
13. **In-Memory Rate Limiter Scope (`backend/app/core/rate_limit.py`)**
    - **Problem**: `SlidingWindowRateLimiter` stores IP timestamps in process memory; works on single-worker Render (`WEB_CONCURRENCY=1`), but does not share state across multiple workers/replicas.
    - **Recommended Change**: Document single-worker scope in `docs/SECURITY_REVIEW.md` (already low-risk for Free-tier single instance).

14. **Historical Frontend TDD Commit Sequence (`reports/coverage-summary.md`)**
    - **Problem**: Frontend Phases 1, 6, 7, 8 committed Vitest tests alongside implementation commits rather than separate `RED -> GREEN` commits (already transparently documented in `reports/coverage-summary.md`).
    - **Recommended Change**: Keep history untouched; enforce strict `RED -> GREEN -> REFACTOR` commit separation for all upcoming Phase B/C/D fixes.

---

## 7. Prioritized Execution Plan (Awaiting Approval)

1. **Phase B — Deployment Architecture & Production Readiness Fixes**:
   - Clean up root `vercel.json`, `.vercelignore`, `backend/vercel_build.py`, `[tool.vercel.scripts]`, and uncommitted root `neon.ts`/`package.json`/`package-lock.json`.
   - Configure `frontend/vercel.json` for Vercel frontend + `/api/(.*)` proxy to Render, and clean up `render.yaml` (`eventra-api` Docker + Managed PostgreSQL).
   - Implement TDD-tested `backend/app/bootstrap_admin.py` (env-driven production admin init) and `image_url` scheme validation in `backend/app/schemas/event.py`.
2. **Phase C — Frontend Navigation, Visual Polish & Seed Media**:
   - Fix duplicated `Admin Studio` nav item in `PublicLayout.tsx` (with test-first regression test).
   - Replace `images.example.com` placeholders in `backend/app/seed.py` and add graceful `onError` / branded fallback artwork.
   - Execute editorial visual refinement on `DiscoverPage`, `EventCard`, and core surfaces while preserving all existing routes/APIs/tests.
3. **Phase D — Full PostgreSQL Verification, Docs, Prompt Archive & Live Deploy**:
   - Run the `10` PostgreSQL integration/concurrency tests against an isolated Neon `test` branch.
   - Archive real unmodified conversation logs in `prompts/`, add `## My AI Usage` to `README.md`, and update `reports/`.
   - Deploy Render backend + Managed PostgreSQL, update `frontend/vercel.json` destination to the live Render API URL, set Vercel `ssoProtection` to `preview`, redeploy Vercel frontend, and verify end-to-end health, auth, booking, and admin flows.
