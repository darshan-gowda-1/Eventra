# EVENTRA — Testing Strategy & Coverage Plan

---

## 1. TDD Philosophy (RED -> GREEN -> REFACTOR)

Every mandatory business rule and endpoint in EVENTRA MUST be developed using strict Test-Driven Development:

1. **RED**: Write a failing automated test describing a single cohesive behavior (e.g., *"reject booking for past event with 409"*). Run the test suite and observe the expected failure.
2. **GREEN**: Write the **minimum** production code required to satisfy the test cleanly.
3. **REFACTOR**: Eliminate duplication, sharpen types/naming, extract helpers, and re-run the full test suite to guarantee zero regressions.
4. **COMMIT**: Commit the clean TDD increment without squashing away the verifiable development history.

---

## 2. Test Pyramid & Database Fidelity

| Layer | Tools | Scope | Database Policy |
| :--- | :--- | :--- | :--- |
| **Backend Unit Tests** | Pytest | `Decimal` calculations, JWT/Argon2 helpers, Pydantic schema validation, service edge cases with fake clock/repos | No DB needed (pure Python) |
| **Backend Integration Tests** | Pytest + HTTPX (`ASGITransport` / TestClient) + PostgreSQL 16 | Full FastAPI -> Dependency -> Service -> Repository -> PostgreSQL stack (`auth`, `events`, `bookings`, search, RBAC, constraints) | **Real PostgreSQL 16** (Alembic migrated) with per-test transaction rollback |
| **Backend Concurrency Tests** | Pytest + `ThreadPoolExecutor` / `asyncio.gather` + PostgreSQL 16 | Simultaneous multi-session bookings, simultaneous cancel + book, simultaneous duplicate `event_code` inserts | **Real PostgreSQL 16** with independent committed sessions (`pool_size >= 15`) and post-test truncation |
| **Frontend Unit & Component Tests** | Vitest + React Testing Library + MSW | Zod schemas, utility formatters, `BookingForm`, `EventSearchFilters`, `AdminRoute`, `BookingCard`, TanStack Query hooks | Mocked HTTP via MSW |
| **End-to-End (E2E) Tests** | Playwright (Chromium) | Full browser flows against running Docker Compose / Vite + FastAPI + PostgreSQL stack | Live PostgreSQL 16 |

> **Anti-Fake Rule (`FR-20`)**: SQLite and in-memory dictionaries are **never** used to test repositories, constraints, `pg_trgm` search, or row-level locking (`FOR UPDATE` semantics do not exist in SQLite).

---

## 3. Coverage Targets

- **Backend Overall Line/Branch Coverage**: `>= 90%` (`pytest --cov=app --cov-branch --cov-fail-under=90`)
- **Backend Critical Business Services (`booking_service.py`, `event_service.py`, `auth_service.py`)**: `>= 95%`
- **Frontend Unit/Component Coverage**: `>= 85%` (`vitest run --coverage`)
- **Mandatory Requirement Coverage**: **100%** of `FR-01` through `FR-20` covered by at least one integration test and E2E journey.

---

## 4. Test Case Catalog (Mapped to `FR-01`..`FR-20`)

### 4.1 Backend Tests (`backend/tests/`)

| Test File | Test Cases | Requirements Covered |
| :--- | :--- | :--- |
| `unit/test_security.py` | `test_argon2_hash_and_verify`, `test_jwt_encode_decode_claims`, `test_expired_jwt_raises_unauthorized`, `test_tampered_jwt_rejected` | `FR-01`, `FR-02` |
| `unit/test_schemas.py` | `test_event_code_trimmed_and_uppercased`, `test_booking_quantity_rejects_zero_and_negative`, `test_price_rejects_negative_or_3_decimals`, `test_date_range_rejects_inverted_bounds` | `FR-04`, `FR-06`, `FR-16`, `FR-17` |
| `unit/test_booking_service.py` | `test_decimal_total_rounds_half_up`, `test_cannot_book_past_event_via_fake_clock`, `test_cannot_cancel_after_event_start_via_fake_clock` | `FR-13`, `FR-18`, `FR-19` |
| `integration/test_auth_api.py` | `test_register_and_login_success`, `test_register_duplicate_email_case_insensitive_409`, `test_register_ignores_admin_role_escalation`, `test_login_wrong_password_401`, `test_me_requires_valid_bearer_token` | `FR-01`, `FR-02`, `FR-03` |
| `integration/test_rbac.py` | `test_user_cannot_create_event_403`, `test_user_cannot_update_event_403`, `test_user_cannot_delete_event_403`, `test_user_cannot_add_seats_403`, `test_unauthenticated_cannot_create_booking_401` | `FR-03`, `FR-04`, `FR-07`, `FR-10` |
| `integration/test_events_api.py` | `test_admin_creates_event_success`, `test_duplicate_event_code_returns_409`, `test_list_events_excludes_past_events_by_default`, `test_admin_updates_event_and_price`, `test_admin_add_seats_increments_total_and_available`, `test_admin_cannot_reduce_total_below_booked`, `test_delete_unbooked_event_204`, `test_delete_event_with_bookings_returns_409` | `FR-04`, `FR-05`, `FR-07`, `FR-10`, `FR-16` |
| `integration/test_event_search.py` | `test_search_by_name_partial_case_insensitive`, `test_search_by_venue`, `test_search_by_category`, `test_search_by_date_range`, `test_search_by_price_range`, `test_combined_filters_and_pagination` | `FR-05`, `FR-06` |
| `integration/test_bookings_api.py` | `test_book_multiple_tickets_deducts_seats`, `test_booking_preserves_price_after_event_price_change`, `test_reject_zero_and_negative_ticket_quantities`, `test_cannot_book_past_event`, `test_cannot_book_more_than_available_seats`, `test_list_my_bookings_returns_only_own_bookings`, `test_cannot_cancel_another_users_booking_403`, `test_cannot_cancel_after_event_started_409`, `test_cancel_booking_restores_seats_atomically`, `test_duplicate_cancellation_rejected_409_and_seats_unchanged` | `FR-08`, `FR-09`, `FR-11`–`FR-15`, `FR-17`–`FR-19` |
| `integration/test_db_persistence.py` | `test_data_persists_across_independent_sessions`, `test_db_check_constraints_enforce_seat_and_quantity_invariants` | `FR-09`, `FR-17`, `FR-20` |
| `concurrency/test_booking_concurrency.py` | `test_10_concurrent_users_booking_3_seats_on_5_seat_event_never_oversells` (only 1 succeeds, 9 get `409 INSUFFICIENT_SEATS`, `available_seats == 2`), `test_concurrent_bookings_exact_sellout` (`available_seats == 0`, total booked `== total_seats`), `test_concurrent_cancel_and_book_maintains_seat_conservation`, `test_concurrent_duplicate_event_code_creation_only_one_succeeds` | `FR-09`, `FR-14`, `FR-15`, `FR-16`, `NFR-02` |

### 4.2 Frontend Unit & Component Tests (`frontend/tests/unit/`)

| Test File | Test Cases |
| :--- | :--- |
| `validation/schemas.test.ts` | Validates `loginSchema`, `registerSchema`, `eventSchema` (future date, price decimals, uppercase code), `bookingSchema` (`quantity >= 1`) |
| `components/EventSearchFilters.test.tsx` | Debounced search, price/date range inputs, URL param sync, reset filters |
| `components/BookingForm.test.tsx` | Quantity bounds, Decimal total preview, disables submit for sold-out/past events, renders `409 INSUFFICIENT_SEATS` banner |
| `components/BookingCard.test.tsx` | Displays snapshot `unit_price`, disables Cancel when `CANCELLED` or past start time, opens confirmation modal |
| `components/RouteGuards.test.tsx` | `ProtectedRoute` redirects guests to `/login`; `AdminRoute` redirects `USER` to `/unauthorized` |

### 4.3 Playwright E2E Suite (`frontend/tests/e2e/`)

| Spec File | End-to-End User & Admin Scenarios |
| :--- | :--- |
| `auth.spec.ts` | Register new user -> login -> persist session across reload -> logout |
| `events-discovery.spec.ts` | Browse upcoming events -> filter by name, venue, category, date range, price range -> inspect event details |
| `booking-lifecycle.spec.ts` | Login -> book 3 tickets -> verify seat count dropped -> verify `/my-bookings` shows locked `unit_price` -> cancel booking -> verify status `CANCELLED` & seats restored -> verify Cancel button unavailable |
| `admin-management.spec.ts` | Login as seeded Admin -> create event -> verify duplicate `event_code` error -> update `ticket_price` (verify existing booking keeps old price) -> add 20 seats -> verify non-admin cannot visit `/admin/events` |
