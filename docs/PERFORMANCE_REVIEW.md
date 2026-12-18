# EVENTRA — Performance & Efficiency Review

Generated: 2026-12-11
Scope: Database Indexes, Query Patterns, Concurrency Contention, API Payloads, Frontend Network Calls & Production Bundle Metrics

---

## 1. Database Query & Indexing Review

### Verified Indexes
- **Migration `0001_initial_schema.py`**:
  - `users`: unique index `uq_users_email` on normalized lowercase `email`.
  - `events`: `uq_events_event_code`, `ix_events_category_start_datetime` (composite), `ix_events_name`, `ix_events_start_datetime`, `ix_events_ticket_price`, `ix_events_venue`.
  - `bookings`: `uq_bookings_booking_reference`, `ix_bookings_event_id`, `ix_bookings_status`, `ix_bookings_user_id_booked_at` (composite covering `GET /api/bookings/me`).
  - `audit_logs`: `ix_audit_logs_actor_user_id`, `ix_audit_logs_created_at`, `ix_audit_logs_entity_type_entity_id`.
  - `refresh_token_sessions`: `uq_refresh_token_sessions_token_hash`, `ix_refresh_token_sessions_expires_at`, `ix_refresh_token_sessions_user_id`.
- **Migration `0002_add_booking_idempotency_key.py`**:
  - Partial unique index `uq_bookings_user_event_idempotency` on `(user_id, event_id, idempotency_key) WHERE idempotency_key IS NOT NULL`.
- **Migration `0003_add_analytics_and_audit_indexes.py`** *(Added in Phase 10)*:
  - `ix_bookings_booked_at` on `bookings(booked_at)` to accelerate Admin Studio date-range telemetry aggregations (`GET /api/admin/analytics`) and ledger sorting (`GET /api/admin/bookings`).
  - `ix_audit_logs_action` on `audit_logs(action)` to accelerate action-filtered activity log lookups (`GET /api/admin/activity`).

### N+1 Query Prevention & Pagination
- `SqlAlchemyBookingRepository.list_by_user`: uses `joinedload(Booking.event)` and capped `page_size` (`<= 100`).
- `SqlAlchemyAdminReadRepository.list_all_bookings`: joins + `joinedload(Booking.user)` and `joinedload(Booking.event)` in single paginated query (`page_size <= 100`).
- `SqlAlchemyAdminReadRepository.list_audit_logs`: uses `joinedload(AuditLog.actor_user)` in single paginated query.
- `SqlAlchemyAdminReadRepository.get_analytics`: computes KPIs, daily trends, and top-5 events in SQL aggregations (`SUM(CASE ...)` / `GROUP BY`) rather than loading rows into Python.

### Pessimistic Lock Contention Guard
- `get_by_id_for_update` executes `SET LOCAL lock_timeout = '3000ms'` on PostgreSQL to prevent indefinite lock queues under high contention, and `BookingService.cancel_booking` uses canonical lock ordering (`events` -> `bookings`) to eliminate deadlocks.

---

## 2. Frontend Network & Asset Optimization

- **Eliminated Redundant API Fetch (`BookingConfirmationPage.tsx`, `useBookings.ts`)**: Added `enabled` gate to `useMyBookings(..., !stateBooking)` so confirmation views navigated immediately after booking reuse router state without firing an extra `GET /api/bookings/me` request.
- **Pagination & Filter Transition Smoothing**: Added `placeholderData: keepPreviousData` in `useEventsSearch`, `useAdminBookings`, and `useAdminActivity` alongside `staleTime: 30_000` in `AppProviders`.
- **Route-Level Code Splitting (`App.tsx`)**: All secondary routes (`ExploreEventsPage`, `EventDetailsPage`, `LoginPage`, `RegisterPage`, `BookingConfirmationPage`, `MyBookingsPage`, `TicketWalletPage`, `AccountPage`, `UnauthorizedPage`, and all 7 `/admin/*` pages) use `React.lazy(...)` + `<Suspense>`.
- **Image & Static Asset Optimization**:
  - Event images use `decoding="async"` (`EventCard`, `DiscoverPage`, `EventDetailsPage`) and `loading="lazy"` on list cards (`EventCard`).
  - Nginx serves static `/assets/` with `gzip on`, `Cache-Control: public, max-age=31536000, immutable`, and `index.html` with `Cache-Control: no-store`.

---

## 3. Observed Production Bundle Size (`npm run build` in `2.87s`)

- `dist/index.html`: `1.01 kB` (`0.53 kB` gzip)
- `dist/assets/index-*.css`: `29.57 kB` (`6.06 kB` gzip)
- Main app entry chunk `dist/assets/index-*.js`: `437.46 kB` (`140.97 kB` gzip)
- Shared Zod schema chunk `dist/assets/schemas-*.js`: `128.20 kB` (`39.40 kB` gzip)
- Route & feature chunks: `0.32 kB` to `9.36 kB` each (`AdminEventsPage`: `9.36 kB` / `3.35 kB` gzip, `ExploreEventsPage`: `6.67 kB` / `2.66 kB` gzip, `EventDetailsPage`: `8.20 kB` / `2.95 kB` gzip)

---

## 4. Known Performance Limitations

- Because PostgreSQL 16 is not running locally on port `5432`, `EXPLAIN (ANALYZE, BUFFERS)` timings against realistic production data volumes (`10k+` events, `100k+` bookings) have not yet been benchmarked locally. On large datasets (`> 50k` rows), `ILIKE '%term%'` event search filters may benefit from PostgreSQL `pg_trgm` GIN indexes if latency rises above budget.
