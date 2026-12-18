# EVENTRA — Project Specification

> **Project**: EVENTRA — Production-Quality Event Ticket Booking System  
> **Context**: Incubyte Software Craftsperson Apprenticeship Assessment  
> **Architecture Style**: Modular Monolith (FastAPI + PostgreSQL + React/TypeScript)  
> **Development Methodology**: Strict Test-Driven Development (RED -> GREEN -> REFACTOR)

---

## 1. Executive Summary

EVENTRA is a full-stack Event Ticket Booking System designed to showcase software craftsmanship: clean modular monolithic architecture, SOLID design, database-backed transactional integrity under concurrent booking load, strict UTC temporal handling, exact `Decimal` monetary arithmetic, and an accessible, responsive user interface.

This document defines the complete functional and non-functional requirements, frontend sitemap, user journeys, administrative workflows, and a 1-to-1 compliance traceability matrix covering every mandatory Incubyte assessment requirement.

---

## 2. Functional Requirements

Each mandatory requirement (`FR-01` through `FR-20`) maps directly to the assessment's 20 mandatory functional requirements.

| ID | Requirement | Actor | Detailed Specification & Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **FR-01** | **User registration and login** | Guest / User | Users register with `full_name`, unique `email` (case-insensitive normalized), and `password` (min 8 chars, complexity validated). Passwords are hashed using **Argon2id** (`pwdlib[argon2]`). Registered users default to `USER` role. Users log in with `email` and `password`; invalid credentials return `401 Unauthorized` with a generic message (no user enumeration). |
| **FR-02** | **Token-based authentication** | Authenticated User / Admin | Successful login issues a signed **JWT Bearer access token** (`sub`, `email`, `role`, `iat`, `exp`, `jti`). Protected endpoints require `Authorization: Bearer <token>`. Missing, malformed, or expired tokens return `401 Unauthorized`. `GET /api/v1/auth/me` returns the authenticated user's profile. |
| **FR-03** | **Role-based access control (RBAC)** | System / Admin / User | Two roles exist: `USER` and `ADMIN`. Role enforcement happens via FastAPI dependency injection (`require_role(UserRole.ADMIN)`). `USER` tokens attempting admin operations receive `403 Forbidden`. Public registration cannot self-assign `ADMIN` role (field ignored/rejected by registration schema). |
| **FR-04** | **Admin-only event creation** | Admin | Admins can create events via `POST /api/v1/events` with `event_code`, `title`, `description`, `venue`, `category`, `starts_at` (future UTC timestamp), `total_seats` (`> 0`), and `ticket_price` (`>= 0`, 2 decimal places). Initial `available_seats` equals `total_seats`. Non-admins receive `403 Forbidden`. |
| **FR-05** | **Listing upcoming events** | Guest / User / Admin | `GET /api/v1/events` returns paginated upcoming events (`starts_at > now_utc`) ordered by `starts_at ASC` by default. Past events are excluded from the default public listing. Admins may pass `include_past=true` to inspect historical events in management views. |
| **FR-06** | **Event search by name, venue, category, date range, and price range** | Guest / User / Admin | `GET /api/v1/events` supports composable query parameters: `name` (case-insensitive substring match on `title`), `venue` (case-insensitive substring), `category` (case-insensitive match), `date_from` and `date_to` (inclusive UTC range on `starts_at`), and `min_price` and `max_price` (inclusive `Decimal` range on `ticket_price`). Invalid ranges (`date_from > date_to` or `min_price > max_price`) return `422 Unprocessable Entity`. |
| **FR-07** | **Admin-only event updates and deletion** | Admin | Admins update events via `PATCH /api/v1/events/{event_id}` and delete events via `DELETE /api/v1/events/{event_id}`. Updating `ticket_price` only affects future bookings (`FR-19`). Updating `total_seats` cannot reduce capacity below already-booked seats. Deleting an event with existing bookings is blocked (`409 Conflict`, `EVENT_HAS_BOOKINGS`) to protect booking history and auditability; events with zero bookings are deleted (`204 No Content`). Non-admins receive `403 Forbidden`. |
| **FR-08** | **Booking multiple tickets** | User / Admin | Authenticated users book `1` to `N` tickets (up to `MAX_TICKETS_PER_BOOKING`, default `20`, and `<= available_seats`) for an upcoming event via `POST /api/v1/bookings`. A single booking record stores `quantity`, `unit_price`, `total_amount`, `status = CONFIRMED`, and `booked_at`. |
| **FR-09** | **Automatic seat deduction** | System | Upon booking confirmation inside an atomic PostgreSQL transaction with row-level locking (`SELECT ... FOR UPDATE` on the event row), `event.available_seats` is decremented by `quantity`. If `available_seats < quantity`, the transaction rolls back and returns `409 Conflict` (`INSUFFICIENT_SEATS`). |
| **FR-10** | **Admin-only addition of seats** | Admin | Admins add capacity to an existing event via `POST /api/v1/events/{event_id}/seats` with `additional_seats` (`int > 0`). Inside a row-locked transaction, both `total_seats` and `available_seats` increase by `additional_seats`. Rejects `<= 0` (`422`) and non-admins (`403`). |
| **FR-11** | **View logged-in user's bookings** | User / Admin | `GET /api/v1/bookings/me` returns paginated bookings belonging strictly to `current_user.id`, ordered by `created_at DESC`, including embedded event summary (`title`, `event_code`, `venue`, `starts_at`), `quantity`, `unit_price`, `total_amount`, `status`, and `cancelled_at`. `GET /api/v1/bookings/{booking_id}` enforces `booking.user_id == current_user.id` (`403 Forbidden` otherwise). |
| **FR-12** | **Cancel only one's own booking** | User / Admin | `POST /api/v1/bookings/{booking_id}/cancel` verifies `booking.user_id == current_user.id`. Any attempt by another user (including another user or admin acting on someone else's personal booking) returns `403 Forbidden` (`BOOKING_OWNERSHIP_REQUIRED`). |
| **FR-13** | **Cancellation only before event start** | User / Admin | Cancellation checks `event.starts_at > now_utc`. If `event.starts_at <= now_utc`, cancellation is rejected with `409 Conflict` (`EVENT_ALREADY_STARTED`). |
| **FR-14** | **Restore seats upon successful cancellation** | System | Inside the same atomic transaction (`SELECT ... FOR UPDATE` on event and booking), `booking.status` transitions to `CANCELLED`, `booking.cancelled_at` is set to `now_utc`, and `event.available_seats` is incremented by `booking.quantity` (guaranteed `<= total_seats`). |
| **FR-15** | **Prevent duplicate cancellation** | System | If `booking.status == CANCELLED`, a subsequent `POST /api/v1/bookings/{booking_id}/cancel` returns `409 Conflict` (`BOOKING_ALREADY_CANCELLED`) without modifying `available_seats`. |
| **FR-16** | **Enforce unique event codes** | System / Admin | `event_code` is trimmed and normalized to uppercase (e.g., `EVT-2026-01`) and enforced by PostgreSQL `UNIQUE` constraint `uq_events_event_code`. Duplicate creation or update returns `409 Conflict` (`EVENT_CODE_ALREADY_EXISTS`). |
| **FR-17** | **Reject invalid ticket quantities** | System | Ticket `quantity` must be a positive integer (`>= 1`, `<= MAX_TICKETS_PER_BOOKING`). Zero, negative, fractional, non-numeric, or missing quantities are rejected with `422 Unprocessable Entity` at Pydantic validation and guarded by DB constraint `CHECK (quantity > 0)`. |
| **FR-18** | **Prevent bookings for past events** | System | Booking creation verifies `event.starts_at > now_utc`. Attempting to book an event whose `starts_at <= now_utc` fails with `409 Conflict` (`CANNOT_BOOK_PAST_EVENT`). |
| **FR-19** | **Store ticket price at booking time** | System | `bookings.unit_price` copies `event.ticket_price` at booking time, and `bookings.total_amount = (unit_price * quantity).quantize(Decimal("0.01"), ROUND_HALF_UP)`. Subsequent admin price edits to `event.ticket_price` never alter existing booking `unit_price` or `total_amount`. |
| **FR-20** | **Use persistent PostgreSQL storage** | System | All state (`users`, `events`, `bookings`, `alembic_version`) is persisted in PostgreSQL 16 via SQLAlchemy 2.0 and Alembic migrations. No in-memory store or SQLite substitute is used as the primary runtime or concurrency-test database. |

---

## 3. Non-Functional Requirements

| Category | ID | Requirement | Target / Mechanism |
| :--- | :--- | :--- | :--- |
| **Performance** | `NFR-01` | API response latency under normal load | `< 150 ms` p95 for event search (`GET /events`) and `< 250 ms` p95 for transactional booking/cancellation (`POST /bookings`, `POST /cancel`), backed by composite B-tree/trigram indexes. |
| **Concurrency & Integrity** | `NFR-02` | Zero overselling under concurrent bookings | `100%` prevention of `available_seats < 0` or `available_seats > total_seats` under concurrent multi-worker load via `SELECT ... FOR UPDATE` + PostgreSQL `CHECK` constraints. |
| **Monetary & Time Accuracy** | `NFR-03` | Exact decimal math & UTC consistency | All monetary fields use `NUMERIC(10, 2)` and Python `Decimal`; all timestamps use PostgreSQL `TIMESTAMPTZ` stored and compared strictly in UTC. |
| **Security** | `NFR-04` | Secure credential & API handling | Argon2id password hashing, signed JWT Bearer auth, strict RBAC, Pydantic/Zod validation, parameterized ORM queries, environment-injected secrets, CORS allowlist. |
| **Availability & Resilience** | `NFR-05` | Containerized health & clean startup | Docker Compose services expose healthchecks (`/api/v1/health` verifies DB connectivity `SELECT 1`); Alembic migrations run idempotently before API startup. |
| **Maintainability** | `NFR-06` | Clean modular monolith & SOLID adherence | Strict separation across routers, dependencies, services, repositories, and models; Ruff linting, Mypy strictness, ESLint, TypeScript `strict: true`. |
| **Observability** | `NFR-07` | Structured logging & request tracing | JSON structured logs with `X-Request-ID` correlation, duration, status code, user ID (never passwords, tokens, or sensitive PII). |
| **Usability & Accessibility** | `NFR-08` | Responsive, accessible UI | Mobile-first Tailwind CSS layout, keyboard-navigable controls, ARIA labels on modals/forms/status badges, explicit inline validation and loading/empty/error states. |

---

## 4. Frontend Sitemap

```mermaid
flowchart TD
    Root["/ (PublicLayout)"] --> Events["/events (Upcoming Events & Search)"]
    Root --> EventDetail["/events/:eventId (Event Details & Booking Form)"]
    Root --> Login["/login (AuthLayout - Login)"]
    Root --> Register["/register (AuthLayout - Register)"]

    Root --> Protected["ProtectedRoute (Authenticated)"]
    Protected --> MyBookings["/my-bookings (My Bookings & Cancel Flow)"]

    Root --> AdminGuard["AdminRoute (role === ADMIN)"]
    AdminGuard --> AdminEvents["/admin/events (Event Inventory & Add Seats)"]
    AdminGuard --> AdminCreate["/admin/events/new (Create Event)"]
    AdminGuard --> AdminEdit["/admin/events/:eventId/edit (Edit Event)"]

    Root --> Unauthorized["/unauthorized (403 Access Denied)"]
    Root --> NotFound["* (404 Not Found)"]
```

| Route | Page Component | Layout | Access Guard | Primary Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `/` | Redirect -> `/events` | `PublicLayout` | Public | Entry point directing directly to upcoming events |
| `/events` | `EventsCatalogPage` | `PublicLayout` | Public | Browse upcoming events, apply multi-criteria search filters, paginate |
| `/events/:eventId` | `EventDetailPage` | `PublicLayout` | Public (Booking action requires auth) | View event metadata, remaining seats, price, and book `1..N` tickets |
| `/login` | `LoginPage` | `AuthLayout` | Guest only (redirects if logged in) | Authenticate with email/password, preserve `returnTo` redirect |
| `/register` | `RegisterPage` | `AuthLayout` | Guest only | Create new user account with Zod client validation |
| `/my-bookings` | `MyBookingsPage` | `PublicLayout` | `ProtectedRoute` (`USER` / `ADMIN`) | View personal bookings, price snapshots, and cancel before event start |
| `/admin/events` | `AdminEventsPage` | `AdminLayout` | `AdminRoute` (`ADMIN`) | Manage all events (upcoming + past), quick add-seats modal, delete unbooked events |
| `/admin/events/new` | `AdminCreateEventPage` | `AdminLayout` | `AdminRoute` (`ADMIN`) | Create new event with unique `event_code` |
| `/admin/events/:eventId/edit` | `AdminEditEventPage` | `AdminLayout` | `AdminRoute` (`ADMIN`) | Update event details, venue, schedule, price, or capacity |
| `/unauthorized` | `UnauthorizedPage` | `PublicLayout` | Public | Clear `403` feedback when non-admin accesses admin routes |
| `*` | `NotFoundPage` | `PublicLayout` | Public | `404` fallback with navigation back to `/events` |

---

## 5. User Journeys

### Journey 1: User Registration & Authentication (`FR-01`, `FR-02`)
1. Guest clicks **Register** in the top navigation bar (`/register`).
2. User enters `Full Name`, `Email`, `Password`, and `Confirm Password`; React Hook Form + Zod validates inputs client-side before submission.
3. Frontend calls `POST /api/v1/auth/register`.
4. Backend validates uniqueness, hashes password with Argon2id, persists user (`role=USER`), and returns `201 Created`.
5. User is navigated to `/login` (with success banner) or logged in seamlessly via `POST /api/v1/auth/login`, storing the JWT token in memory/session context and hydrating `GET /api/v1/auth/me`.

### Journey 2: Event Discovery & Multi-Criteria Search (`FR-05`, `FR-06`)
1. Visitor lands on `/events`. TanStack Query fetches `GET /api/v1/events` (default `upcoming_only=true`).
2. Visitor uses the search filter bar: keyword (`name`), `venue`, `category`, `date_from`/`date_to`, and `min_price`/`max_price`.
3. Filter state synchronizes with URL query parameters (shareable/bookmarkable searches) and debounces API requests (`300 ms`).
4. Results update cleanly with skeleton loaders, seat availability badges (`Available`, `Low Stock`, `Sold Out`), and empty-state reset controls.

### Journey 3: Multi-Ticket Booking & Price Snapshot (`FR-08`, `FR-09`, `FR-17`, `FR-18`, `FR-19`)
1. Authenticated user opens `/events/:eventId`.
2. Page displays `title`, `event_code`, `venue`, localized UTC-converted start time, `ticket_price`, and real-time `available_seats`.
3. User selects ticket quantity (`>= 1`, bounded by `min(available_seats, 20)`); UI live-calculates estimated total using integer-cent / decimal-safe formatting.
4. User clicks **Confirm Booking** -> `POST /api/v1/bookings`.
5. On `201 Created`, TanStack Query invalidates `['event', eventId]`, `['events']`, and `['my-bookings']`, displays booking confirmation with locked `unit_price` and `total_amount`, and links to `/my-bookings`.
6. If another user bought the remaining seats milliseconds earlier, backend returns `409 Conflict` (`INSUFFICIENT_SEATS`); UI displays a clear banner and refreshes remaining seat count.

### Journey 4: Viewing Bookings & Pre-Start Cancellation (`FR-11`, `FR-12`, `FR-13`, `FR-14`, `FR-15`)
1. User opens `/my-bookings` -> `GET /api/v1/bookings/me`.
2. Bookings render as cards showing `event_code`, `title`, `starts_at`, `quantity`, `unit_price` (locked at booking time), `total_amount`, and status (`CONFIRMED` or `CANCELLED`).
3. **Cancel Booking** button is enabled only when `status === 'CONFIRMED'` and `starts_at > now`.
4. User confirms cancellation in an accessible confirmation modal -> `POST /api/v1/bookings/{id}/cancel`.
5. Backend verifies ownership, pre-start timing, non-cancelled status, restores `quantity` seats to the event, and returns updated booking (`CANCELLED`). UI updates badge and invalidates event caches.

---

## 6. Admin Workflows

### Workflow 1: Create Event (`FR-03`, `FR-04`, `FR-16`)
1. Admin navigates to `/admin/events` -> clicks **Create Event** (`/admin/events/new`).
2. Admin fills `event_code` (auto-uppercased preview), `title`, `description`, `venue`, `category`, `starts_at` (future date-time), `total_seats` (`> 0`), and `ticket_price` (`>= 0.00`).
3. Submitting calls `POST /api/v1/events`. If `event_code` already exists, API returns `409 Conflict` and the form displays an inline error on the `event_code` field.

### Workflow 2: Update Event & Capacity (`FR-07`, `FR-10`, `FR-19`)
1. From `/admin/events`, Admin selects **Edit** on an event (`/admin/events/:eventId/edit`) to modify metadata, schedule, or `ticket_price` via `PATCH /api/v1/events/{id}`.
2. To add more seats without risking seat-math discrepancies, Admin clicks **Add Seats** on `/admin/events` -> enters `additional_seats > 0` -> `POST /api/v1/events/{id}/seats`. Both `total_seats` and `available_seats` increment immediately.

### Workflow 3: Delete Event Safely (`FR-07`)
1. Admin clicks **Delete** on an event in `/admin/events` and confirms in a destructive-action modal.
2. Backend executes `DELETE /api/v1/events/{id}`.
3. If the event has zero bookings, it is deleted (`204 No Content`). If bookings exist, backend returns `409 Conflict` (`EVENT_HAS_BOOKINGS`) and UI explains that events with booking records cannot be deleted.

---

## 7. Assessment Compliance Checklist & Traceability Matrix

Every mandatory requirement is mapped below to its concrete implementation location and automated verification test.

### 7.1 Mandatory Functional Requirements Matrix

| Req ID | Mandatory Requirement | Backend Implementation | DB / Constraint | Frontend Implementation | Automated Test Mapping |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **FR-01** | User registration & login | `routers/auth.py` (`register`, `login`), `services/auth_service.py` | `users.email` `UNIQUE`, `password_hash` `NOT NULL` | `RegisterPage.tsx`, `LoginPage.tsx`, `authSchema.ts` | `test_auth_api.py::test_register_and_login_success`, `test_auth_service.py::test_duplicate_email_rejected`, `auth.spec.ts` |
| **FR-02** | Token-based authentication | `core/security.py` (`create_access_token`, `decode_access_token`), `dependencies/auth.py` (`get_current_user`) | `users.id` UUID PK | `api/client.ts` (Bearer interceptor), `AuthContext.tsx` | `test_auth_api.py::test_protected_route_requires_valid_jwt`, `test_security.py::test_expired_token_rejected` |
| **FR-03** | Role-based access control | `dependencies/auth.py` (`require_admin`), `models/user.py` (`UserRole`) | `users.role` enum (`USER`, `ADMIN`) | `AdminRoute.tsx`, conditional Admin nav in `Navbar.tsx` | `test_rbac.py::test_user_cannot_access_admin_endpoints`, `AdminRoute.test.tsx` |
| **FR-04** | Admin-only event creation | `routers/events.py::create_event`, `services/event_service.py::create_event` | `events` table constraints | `AdminCreateEventPage.tsx`, `EventForm.tsx` | `test_events_api.py::test_admin_creates_event_success`, `test_events_api.py::test_non_admin_cannot_create_event` |
| **FR-05** | Listing upcoming events | `routers/events.py::list_events`, `repositories/event_repo.py::search_events` (`starts_at > now_utc`) | Index `ix_events_starts_at` | `EventsCatalogPage.tsx`, `useEvents.ts` | `test_events_api.py::test_list_events_excludes_past_events_by_default` |
| **FR-06** | Event search (name, venue, category, date range, price range) | `schemas/event.py::EventSearchParams`, `repositories/event_repo.py::search_events` | Composite & search indexes on `events` | `EventSearchFilters.tsx`, `EventsCatalogPage.tsx` | `test_event_search.py::test_search_by_all_filter_combinations`, `EventSearchFilters.test.tsx` |
| **FR-07** | Admin-only event updates & deletion | `routers/events.py` (`update_event`, `delete_event`), `services/event_service.py` | `FK bookings.event_id ON DELETE RESTRICT` | `AdminEditEventPage.tsx`, `AdminEventsPage.tsx` | `test_events_api.py::test_admin_update_and_delete_event`, `test_events_api.py::test_delete_event_with_bookings_returns_409` |
| **FR-08** | Booking multiple tickets | `routers/bookings.py::create_booking`, `services/booking_service.py::create_booking` | `bookings.quantity` | `BookingForm.tsx`, `EventDetailPage.tsx` | `test_bookings_api.py::test_book_multiple_tickets_success`, `BookingForm.test.tsx` |
| **FR-09** | Automatic seat deduction | `services/booking_service.py::create_booking`, `repositories/event_repo.py::get_by_id_for_update` | `CHECK (available_seats >= 0)` | `EventDetailPage.tsx` cache invalidation | `test_booking_service.py::test_booking_deducts_available_seats`, `test_booking_concurrency.py::test_concurrent_bookings_never_oversell` |
| **FR-10** | Admin-only addition of seats | `routers/events.py::add_seats`, `services/event_service.py::add_seats` | `CHECK (available_seats <= total_seats)` | `AddSeatsModal.tsx`, `AdminEventsPage.tsx` | `test_events_api.py::test_admin_add_seats_increments_totals`, `test_events_api.py::test_user_cannot_add_seats` |
| **FR-11** | View logged-in user's bookings | `routers/bookings.py::list_my_bookings`, `repositories/booking_repo.py::list_by_user` | Index `ix_bookings_user_id_created_at` | `MyBookingsPage.tsx`, `useMyBookings.ts` | `test_bookings_api.py::test_list_my_bookings_returns_only_own_bookings` |
| **FR-12** | Cancel only one's own booking | `services/booking_service.py::cancel_booking` (`booking.user_id != actor.id -> ForbiddenError`) | `bookings.user_id` FK | `MyBookingsPage.tsx` | `test_bookings_api.py::test_cannot_cancel_another_users_booking` |
| **FR-13** | Cancellation only before event start | `services/booking_service.py::cancel_booking` (`event.starts_at <= now_utc -> ConflictError`) | `events.starts_at` `TIMESTAMPTZ` | `BookingCard.tsx` (disabled state + server enforcement) | `test_booking_service.py::test_cannot_cancel_after_event_started` |
| **FR-14** | Restore seats upon successful cancellation | `services/booking_service.py::cancel_booking` (`event.available_seats += booking.quantity`) | `CHECK (available_seats <= total_seats)` | `MyBookingsPage.tsx` cache invalidation | `test_booking_service.py::test_cancel_booking_restores_seats_atomically` |
| **FR-15** | Prevent duplicate cancellation | `services/booking_service.py::cancel_booking` (`status == CANCELLED -> ConflictError`) | `bookings.status`, `cancelled_at` | `BookingCard.tsx`, `MyBookingsPage.tsx` | `test_booking_service.py::test_duplicate_cancellation_rejected_and_seats_unchanged` |
| **FR-16** | Enforce unique event codes | `services/event_service.py` (uppercase normalization + check), `IntegrityError` handler | `UNIQUE uq_events_event_code` | `EventForm.tsx` inline `409` feedback | `test_events_api.py::test_duplicate_event_code_returns_409` |
| **FR-17** | Reject invalid ticket quantities | `schemas/booking.py::CreateBookingRequest` (`Field(ge=1, le=20)`), `BookingService` | `CHECK (quantity > 0)` | `BookingForm.tsx` Zod schema (`int().min(1)`) | `test_bookings_api.py::test_reject_zero_and_negative_ticket_quantities` |
| **FR-18** | Prevent bookings for past events | `services/booking_service.py::create_booking` (`event.starts_at <= now_utc`) | `events.starts_at` `TIMESTAMPTZ` | `EventDetailPage.tsx` | `test_booking_service.py::test_cannot_book_past_event` |
| **FR-19** | Store ticket price at booking time | `services/booking_service.py::create_booking` (`unit_price = event.ticket_price`) | `bookings.unit_price`, `bookings.total_amount` `NUMERIC(10,2)` | `BookingCard.tsx` displays `unit_price` & `total_amount` | `test_booking_service.py::test_booking_preserves_price_after_event_price_change` |
| **FR-20** | Persistent PostgreSQL storage | `core/database.py`, `alembic/versions/*`, `docker-compose.yml` | PostgreSQL 16 volumes (`pgdata`) | N/A (backed via API) | `test_db_persistence.py`, all integration & concurrency tests running against real PostgreSQL |

### 7.2 Engineering, TDD, Git & AI Governance Checklist

- [x] **Modular Monolith & Clean Layers**: Defined in [SYSTEM_ARCHITECTURE.md](file:///c:/Users/Darshan/Pictures/chatgpt%20EVENTRA/docs/SYSTEM_ARCHITECTURE.md).
- [x] **SOLID & Dependency Injection**: Services depend on repository protocols/interfaces injected via FastAPI `Depends`.
- [x] **Concurrency Safety**: Pessimistic row-level locking (`SELECT ... FOR UPDATE`) + PostgreSQL `CHECK` constraints specified in [BUSINESS_RULES.md](file:///c:/Users/Darshan/Pictures/chatgpt%20EVENTRA/docs/BUSINESS_RULES.md).
- [x] **Decimal & UTC Standards**: `NUMERIC(10, 2)` / `Decimal` and `TIMESTAMPTZ` UTC enforced across [DATABASE_DESIGN.md](file:///c:/Users/Darshan/Pictures/chatgpt%20EVENTRA/docs/DATABASE_DESIGN.md) and [API_SPECIFICATION.md](file:///c:/Users/Darshan/Pictures/chatgpt%20EVENTRA/docs/API_SPECIFICATION.md).
- [x] **TDD Strategy**: Strict RED-GREEN-REFACTOR sequence documented in [TESTING_STRATEGY.md](file:///c:/Users/Darshan/Pictures/chatgpt%20EVENTRA/docs/TESTING_STRATEGY.md) and [IMPLEMENTATION_ROADMAP.md](file:///c:/Users/Darshan/Pictures/chatgpt%20EVENTRA/docs/IMPLEMENTATION_ROADMAP.md).
- [x] **Git & AI Audit Policy**: Atomic un-squashed TDD commits, `prompts/` raw transcript storage policy (no fabricated exports), and AI co-author trailer format documented in [IMPLEMENTATION_ROADMAP.md](file:///c:/Users/Darshan/Pictures/chatgpt%20EVENTRA/docs/IMPLEMENTATION_ROADMAP.md).
