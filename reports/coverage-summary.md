# EVENTRA Coverage Summary & TDD Audit

Generated: 2026-12-11

> Historical Phase 9 coverage/TDD snapshot. Coverage was not regenerated during Phase 11 verification, so these percentages and counts are not current Phase 11 measurements. Current phase test totals and blockers are in `reports/phase-review.md`. The TDD audit below documents historical commit evidence and must not be interpreted as evidence of Phase 11 commits; the workspace `.git` directory is read-only during this review.

---

## 1. Coverage Targets vs Actual Observed Results

### 1.1 Backend (`pytest --cov=app`) — 98 Executed Tests (Including Live Neon PostgreSQL)

| Scope | Target | Observed | Status | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **Overall Backend (`backend/app`)** | `>= 80%` | **93%** (`1758` stmts, `116` missed) | **Met** | Full 98-test run including live Neon PostgreSQL `test` branch (`br-sparkling-flower-bf7djss9`) |
| `app/services/booking_service.py` | `>= 90%` | **100%** (`90/90` stmts) | **Met** | Includes `IntegrityError` idempotency race, rollback, 50-way contention, & simultaneous double-cancel |
| `app/services/admin_service.py` | `>= 90%` | **100%** (`25/25` stmts) | **Met** | Real analytics, booking ledger, and audit activity paths |
| `app/services/auth_service.py` | `>= 90%` | **99%** (`94/95` stmts) | **Met** | Includes `ADMIN_EMAILS` env allowlist & `bootstrap_admin.py` |
| `app/services/event_service.py` | `>= 90%` | **99%** (`107/108` stmts) | **Met** | Includes `image_url` scheme check & `is_sold_out`/`has_started` |
| `app/api/*` (routers) | — | **95%–100%** | — | `admin.py`, `bookings.py`, `events.py` at `100%`; `auth.py` at `98%`; `health.py` at `95%` |
| `app/repositories/*_repo.py` | — | **29%–85%** | **Verified on PG** | `event_repo.py` at `85%`, `user_repo.py` at `81%`, `booking_repo.py` at `70%` |

### 1.2 Frontend (`vitest run --coverage`) — 33 Executed Tests

| Scope | Target | Observed | Status | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **Frontend Important Application Logic** (`src/`, excl. entry/barrel/type/showcase files) | `>= 80%` | **87.35%** Stmts / **87.35%** Lines (`77.18%` Branches) | **Met** | Measured via `@vitest/coverage-v8` across 6 test files (33 tests) |
| `src/components/ui/*` | — | **96.44%** | **Met** | Reusable accessible design system primitives |
| `src/features/admin/*` | — | **95.28%** | **Met** | `EventForm` (95.85%), `validation.ts` (100%), `AddSeatsModal` (93.84%), `BookingTrendsChart` (89.70%) |
| `src/features/auth/*` | — | **84.27%** | **Met** | `AuthProvider` (82.22%), `ProtectedRoute`/`AdminRoute` (76.31%), `validation.ts` (100%) |
| `src/hooks/*` | — | **86.39%** | **Met** | `useAdmin`, `useBookings`, `useEvents` at **100%** |
| `src/services/*` | — | **87.91%** | **Met** | `adminService` & `eventService` & `bookingService` at **100%**; `authService` at `87.87%` |
| `src/pages/*` & `src/pages/admin/*` | — | **86.81%** / **89.87%** | **Met** | `DiscoverPage` (94.11%), `AdminDashboard` (91.97%), `AdminEvents` (91.70%), `AdminAnalytics` (90.19%) |

---

## 2. Git History TDD Evidence Audit

Inspected full chronological commit log (`git log --stat --oneline`) across all phases:

### Phases with Verified Test-First (RED -> GREEN) Commit Sequence
- **Phase 1 Backend Infrastructure**: `6d9682e test(backend): add failing tests...` -> `65057c0 feat(backend): implement FastAPI app...` (**Verified TDD**)
- **Phase 2 Database & Domain Models**: `7fb70bb test(db): add failing unit and PostgreSQL integration tests...` -> `30db16c feat(db): implement SQLAlchemy 2 models...` (**Verified TDD**)
- **Phase 3 Auth & RBAC**: `f757452 test(auth): add failing tests...` -> `dc44761 feat(auth): implement registration...` (**Verified TDD**)
- **Phase 4 Event Management Backend**: `ec9b0d5 test(events): add failing unit, API, and PostgreSQL integration tests...` -> `90eba22 feat(events): implement authenticated event CRUD...` (**Verified TDD**)
- **Phase 5 Booking Engine & Concurrency**: `ff3fb20 test(bookings): add failing tests for booking, cancellation, rollback, idempotency, and concurrency` -> `e41df7a feat(bookings): implement transactional booking engine...` (**Verified TDD**)
- **Phase 8 Admin Backend Telemetry**: `82da216 test(admin): add failing tests for admin analytics...` -> `433ccb3 feat(admin): implement admin-only analytics...` (**Verified TDD**)

### Phases with Identified TDD Process Gaps (Transparent Assessment)
- **Frontend Phases 1, 6, 7, and 8** (`97f29b0`, `53094c9`, `05ad17c`, `08eaa27`): Although automated Vitest/RTL tests were authored alongside each phase (and `AdminStudio.test.tsx` was expanded in `2e59df6`), **failing frontend tests were NOT committed separately prior to the corresponding `feat(frontend)` implementation commit**.
- **Phase 3/7 Auth Cookie Update** (`4b60483`): Added `HttpOnly` refresh cookie handling and its integration test together in one commit rather than separate RED -> GREEN commits.

### Transparent Remediation Plan
1. Do not rewrite or falsify historical Git commits.
2. Backfill missing behavioral test cases independently from `docs/BUSINESS_RULES.md` rather than implementation code (completed in Phase 9 via `test_service_edge_cases_and_concurrency.py`, expanded `DiscoverPage` error/retry tests, and the 16-scenario Playwright E2E suite).
3. Enforce a pre-merge rule going forward for all frontend and backend stories: commit failing `test(...)` specs before any `feat(...)` / `fix(...)` implementation commit.
