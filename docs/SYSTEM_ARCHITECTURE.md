# EVENTRA — System Architecture

---

## 1. Architectural Style: Modular Monolith

EVENTRA uses a **Modular Monolith** architecture rather than microservices.

### Why Modular Monolith?
1. **ACID Transactional Integrity**: Booking creation, seat deduction, price snapshotting, and cancellation seat restoration require strong atomic transactions across `events` and `bookings` in a single PostgreSQL database. A modular monolith achieves this natively with row-level locking without distributed sagas or eventual-consistency hazards.
2. **Low Operational Complexity**: Single deployable backend container + PostgreSQL + SPA frontend keeps Docker Compose, CI/CD, and local development fast and deterministic—avoiding overengineering.
3. **Clear Domain Boundaries**: Inside `backend/app/`, domains (`auth`, `events`, `bookings`) communicate through explicit service interfaces and shared core primitives, preserving clean modularity if extraction is ever needed later.

---

## 2. System Context & Container Diagrams

```mermaid
flowchart LR
    Guest["Guest / Customer Browser"] -->|"HTTPS / React SPA"| Frontend["Frontend Container (Vite / Nginx)"]
    Admin["Admin Browser"] -->|"HTTPS / React SPA"| Frontend
    Frontend -->|"REST JSON + Bearer JWT (/api/v1/*)"| Backend["Backend Container (FastAPI + Uvicorn)"]
    Backend -->|"SQLAlchemy 2.0 + psycopg (Transactions + FOR UPDATE)"| DB[("PostgreSQL 16 Persistent Volume")]
```

### Backend Layered Architecture

```mermaid
flowchart TD
    R["API Routers (app/routers/) - HTTP parsing, status codes, OpenAPI"] --> D["Dependencies (app/dependencies/) - DI wiring, get_current_user, require_admin, DB session"]
    D --> S["Services (app/services/) - Business rules, transaction boundaries, locking orchestration"]
    S --> Repo["Repositories (app/repositories/) - SQLAlchemy 2 queries, SELECT FOR UPDATE"]
    Repo --> M["Database Models (app/models/) - ORM mappings, constraints"]
    R --> Sch["Schemas (app/schemas/) - Pydantic v2 request/response DTOs"]
    S --> Exc["Exceptions (app/exceptions/) - Domain exceptions"]
    D --> Sec["Security (app/security/) - Argon2id hashing, PyJWT"]
    BackendCross["Core Config & Logging (app/core/) - pydantic-settings, structlog/JSON logging"] -.-> R
    BackendCross -.-> S
```

### Backend Layer Responsibilities (Strict Boundaries)

| Layer | Directory | Allowed Responsibilities | Forbidden Responsibilities |
| :--- | :--- | :--- | :--- |
| **API Routers** | `app/routers/` | Route definitions, HTTP method/status codes, calling service methods, returning Pydantic schemas | SQL queries, business rule validation, `Decimal` math, `db.commit()` |
| **Dependencies** | `app/dependencies/` | Request-scoped DB session lifecycle, service factory wiring, JWT extraction, RBAC checks | Business calculations, direct SQL mutations |
| **Schemas** | `app/schemas/` | Pydantic v2 input validation, normalization (trim/uppercase `event_code`, UTC check), serialization | Database access, HTTP status raising |
| **Services** | `app/services/` | All domain business rules, transaction boundaries, lock orchestration, domain exception raising | FastAPI `Request`/`Response`/`HTTPException` imports |
| **Repositories** | `app/repositories/` | Encapsulated SQLAlchemy 2.0 `select`/`insert`/`update`/`delete`, `with_for_update()` | Business rule checks (e.g., past-event check), HTTP handling |
| **Models** | `app/models/` | Declarative ORM classes, table names, column types, `CHECK` and `UNIQUE` constraints | Business workflows |
| **Core Config** | `app/core/` | Typed `pydantic-settings` configuration, SQLAlchemy engine/session factory, structured logging | Hardcoded secrets |
| **Security** | `app/security/` | Argon2id password hashing/verification (`pwdlib[argon2]`), JWT encode/decode (`PyJWT`) | User database queries |
| **Exceptions** | `app/exceptions/` | Domain exceptions (`DomainError`, `NotFoundError`, `ConflictError`, `ForbiddenError`, `UnauthorizedError`) + FastAPI exception handlers | Silent error swallowing |
| **Logging** | `app/core/logging.py` | JSON log formatting, request ID propagation, safe field redaction | Logging credentials, tokens, or raw passwords |

---

## 3. Frontend Layered Architecture

```text
Pages -> Layouts -> Features -> Components -> Hooks -> Services -> API Client
                                  |            |
                              Validation     Types / Context / Utilities
```

| Layer | Directory | Responsibility |
| :--- | :--- | :--- |
| **Pages** | `src/pages/` | Route-level components composing layouts and feature modules |
| **Layouts** | `src/layouts/` | `PublicLayout` (navbar + footer), `AuthLayout`, `AdminLayout` (sidebar + admin header) |
| **Features** | `src/features/` | Domain UI modules (`auth/`, `events/`, `bookings/`, `admin/`) containing feature-specific forms and views |
| **Components** | `src/components/` | Reusable UI primitives (`Button`, `Input`, `Modal`, `Badge`, `Pagination`, `EmptyState`, `ErrorBanner`) |
| **Hooks** | `src/hooks/` | TanStack Query hooks (`useEvents`, `useEventDetail`, `useMyBookings`, `useBookTickets`, `useCancelBooking`) and `useAuth` |
| **Services** | `src/services/` | Typed endpoint wrappers (`authService.ts`, `eventService.ts`, `bookingService.ts`) |
| **API Client** | `src/api/` | Configured HTTP client (`fetch`/Axios wrapper) attaching Bearer JWT, `X-Request-ID`, and normalizing API error envelopes |
| **Types** | `src/types/` | Strict TypeScript interfaces matching backend OpenAPI contracts |
| **Validation** | `src/validation/` | Zod schemas shared with React Hook Form (`loginSchema`, `registerSchema`, `eventSchema`, `bookingSchema`) |
| **Context / Providers** | `src/context/` | `AuthProvider` (session state, token storage, hydration), `QueryClientProvider`, `ToastProvider` |
| **Utilities** | `src/utils/` | UTC-to-local date formatting, `Decimal`-safe currency formatting, query string builders |

The public discovery experience keeps its visual scene in `src/features/experience/`: `EventraOrbit` owns reduced-motion/WebGL/mobile capability checks and the static SVG fallback, while the lazy `OrbitCanvas` owns the React Three Fiber/Drei scene. Search/filter state remains in the route page and is sent through the existing typed event service. The booking wallet's period tabs use the additive `period` filter on `GET /api/bookings/me`, which is applied before server pagination.

---

## 4. SOLID Principles Application

- **Single Responsibility (SRP)**: Routers handle HTTP only; Services enforce domain rules only; Repositories execute SQL only; `security/` handles cryptography only.
- **Open/Closed (OCP)**: Search filtering composes modular filter specifications cleanly without rewriting query execution pipelines; domain exceptions inherit from `DomainError` mapped generically by the global handler.
- **Liskov Substitution (LSP)**: Repository interfaces (`EventRepositoryProtocol`, `BookingRepositoryProtocol`, `UserRepositoryProtocol`) allow seamless substitution in isolated unit tests without violating service contracts.
- **Interface Segregation (ISP)**: Services depend only on narrow repository methods they use rather than monolithic "god" DAOs.
- **Dependency Inversion (DIP)**: Services depend on abstractions/injected repositories and clock/config providers, wired cleanly via FastAPI `Depends`.

---

## 5. Authentication & Authorization Flow

### Cryptography & Token Design
- **Password Hashing**: **Argon2id** via `pwdlib[argon2]` (`argon2-cffi`). Chosen over legacy `passlib` (unmaintained on Python 3.12+) and `bcrypt` (72-byte limit). Dummy verification runs on unknown email lookups to reduce timing side-channel differences.
- **JWT Access Tokens**: Short-lived tokens (`15 min` default) signed with `HS256` via `PyJWT` using `JWT_SECRET_KEY` (`>= 32` bytes from environment, enforced in production).
- **Access Token Claims** (minimal identity & authorization):
  ```json
  {
    "sub": "8a4f2c10-...",
    "role": "CUSTOMER",
    "type": "access",
    "iat": 1765447200,
    "exp": 1765448100,
    "jti": "c91b2e44-..."
  }
  ```
- **Refresh Token Sessions & Rotation**:
  - High-entropy opaque tokens (`secrets.token_urlsafe(48)`) are generated on login and stored in `refresh_token_sessions` **exclusively as SHA-256 digests** (`token_hash`).
  - `POST /api/auth/refresh` validates expiry & non-revocation, revokes the presented session, and issues a fresh access + refresh token pair.
  - **Reuse Detection**: Presenting an already-revoked refresh token immediately revokes all active refresh sessions for that user and logs a `REFRESH_TOKEN_REUSE_DETECTED` audit event.
  - `POST /api/auth/logout` revokes the submitted refresh token session (`204 No Content`) and clears the `HttpOnly` refresh cookie.
- **Frontend Token-Storage Strategy**:
  - Short-lived `access_token` (`15 min`) is stored **strictly in React memory** (`AuthProvider` ref/state) — never written to `localStorage` or `sessionStorage`.
  - Refresh tokens are delivered and rotated via an **`HttpOnly; SameSite=Lax; Path=/api/auth` cookie** (`Secure=True` in production), preventing JavaScript XSS access to long-lived credentials.
  - On page reload or `401` expiry, `apiClient` executes a single-flight `POST /api/auth/refresh` (`credentials: "include"`) to rotate the cookie and hydrate a fresh in-memory access token.
- **Rate Limiting**: `SlidingWindowRateLimiter` guards `/api/auth/register`, `/api/auth/login`, and `/api/auth/refresh` (`429 RATE_LIMIT_EXCEEDED` + `Retry-After` header), complemented by Nginx `limit_req` at the deployment edge for multi-worker deployments.

### Sequence Diagram: Authentication, Refresh & RBAC Enforcement

```mermaid
sequenceDiagram
    actor Client as Browser / Client
    participant Rate as SlidingWindowRateLimiter
    participant Router as FastAPI Auth / Admin Router
    participant Dep as Auth Dependencies
    participant Sec as Security (PyJWT / Argon2id)
    participant Svc as AuthService
    participant DB as PostgreSQL

    Client->>Router: POST /api/auth/login (email, password)
    Router->>Rate: enforce_auth_rate_limit(client_ip)
    Rate-->>Router: Allowed (or 429)
    Router->>Svc: login(email, password)
    Svc->>DB: SELECT user WHERE email = lower(email)
    DB-->>Svc: User row (password_hash, role)
    Svc->>Sec: verify_password(password, password_hash)
    Sec-->>Svc: True
    Svc->>Sec: create_access_token(sub, role) + generate_refresh_token()
    Svc->>DB: INSERT refresh_token_sessions (SHA-256 token_hash) + audit_logs
    Svc-->>Router: Internal token result (access + refresh)
    Router-->>Client: 200 OK { access_token, expires_in, user }
    Router-->>Client: Set-Cookie HttpOnly refresh token

    Note over Client,DB: Subsequent Admin-Protected Request
    Client->>Router: Admin Endpoint (Authorization: Bearer JWT)
    Router->>Dep: require_admin() -> get_current_user()
    Dep->>Sec: decode_access_token(token)
    Sec-->>Dep: AccessTokenClaims (sub, role)
    Dep->>DB: SELECT user WHERE id = sub
    DB-->>Dep: User (role = CUSTOMER)
    Dep-->>Client: 403 Forbidden { error: { code: "ADMIN_REQUIRED" } }
```

---

## 6. Error-Handling Strategy

### Unified Backend Error Envelope
Every error response (domain error, validation error, authentication failure, unexpected 500) returns a deterministic JSON structure:

```json
{
  "error": {
    "code": "INSUFFICIENT_SEATS",
    "message": "Only 2 seats remain for event TECH-CONF-2026.",
    "details": {
      "event_id": "550e8400-e29b-41d4-a716-446655440000",
      "requested_quantity": 5,
      "available_seats": 2
    },
    "request_id": "req_01J...",
    "timestamp": "2026-12-11T10:05:00Z"
  }
}
```

### Exception Hierarchy & HTTP Mapping

| Domain Exception | HTTP Status | Error Code Examples |
| :--- | :--- | :--- |
| `ValidationError` / `RequestValidationError` | `422 Unprocessable Entity` | `VALIDATION_ERROR` (includes field-level `details.errors[]`) |
| `UnauthorizedError` | `401 Unauthorized` | `INVALID_CREDENTIALS`, `TOKEN_EXPIRED`, `AUTHENTICATION_REQUIRED` |
| `ForbiddenError` | `403 Forbidden` | `ADMIN_REQUIRED`, `BOOKING_OWNERSHIP_REQUIRED` |
| `NotFoundError` | `404 Not Found` | `EVENT_NOT_FOUND`, `BOOKING_NOT_FOUND` |
| `ConflictError` | `409 Conflict` | `EMAIL_ALREADY_EXISTS`, `EVENT_CODE_ALREADY_EXISTS`, `INSUFFICIENT_SEATS`, `CANNOT_BOOK_PAST_EVENT`, `EVENT_ALREADY_STARTED`, `BOOKING_ALREADY_CANCELLED`, `EVENT_HAS_BOOKINGS` |
| `Unhandled Exception` | `500 Internal Server Error` | `INTERNAL_SERVER_ERROR` (stack trace logged internally; generic safe message returned) |

### Frontend Error Handling
- `api/client.ts` parses the `error` envelope into a typed `ApiError` class preserving `code`, `message`, `details`, and `status`.
- **401 Handling**: Global interceptor clears stale auth state and redirects to `/login?returnTo=...`.
- **Form Validation (`422` / `409`)**: React Hook Form maps field errors (e.g., duplicate `event_code` -> `setError("event_code", ...)`), while transactional conflicts (`INSUFFICIENT_SEATS`) display accessible alert banners and trigger TanStack Query refetch.

---

## 7. Security Requirements

1. **Password Storage**: Argon2id (`time_cost=2`, `memory_cost=65536`, `parallelism=1` minimum defaults via `pwdlib[argon2]`). Plaintext passwords are never logged or persisted.
2. **JWT Integrity**: Strict algorithm pinning (`algorithms=["HS256"]`), `exp` and `sub` validation, constant-time signature check.
3. **Secrets Management**: All sensitive configuration (`DATABASE_URL`, `JWT_SECRET_KEY`) loaded via `pydantic-settings` from environment variables; `.env` is gitignored and `.env.example` holds placeholder non-secret defaults only.
4. **SQL Injection Defense**: 100% SQLAlchemy ORM parameterized queries; zero raw string interpolation into SQL.
5. **CORS & Headers**: Explicit `CORS_ORIGINS` allowlist (no wildcard `*` with credentials), plus security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`) configured at FastAPI/Nginx layer.
6. **Privilege Escalation Prevention**: `RegisterRequest` explicitly forbids/ignores `role`; `ADMIN` creation occurs only via controlled CLI seed/migration script or existing admin tooling.
7. **Abuse & Enumeration Controls**: Generic login error (`Invalid email or password`), UUID primary keys preventing sequential ID scraping, bounded `page_size <= 100` and `MAX_TICKETS_PER_BOOKING = 20`.

---

## 8. Deployment Architecture

```mermaid
flowchart TB
    subgraph DockerCompose["Docker Compose Network (eventra-net)"]
        Nginx["frontend (Nginx + Built React SPA) :3000 -> :80"]
        API["backend (FastAPI + Uvicorn) :8000"]
        Migrate["migrator (alembic upgrade head)"]
        Postgres["db (PostgreSQL 16-alpine) :5432"]
        PGVol[("postgres_data Volume")]
    end

    User["User / Playwright Browser"] -->|HTTP :3000| Nginx
    Nginx -->|"/api/* proxy"| API
    API -->|TCP :5432| Postgres
    Migrate -->|"runs on startup before API"| Postgres
    Postgres --- PGVol
```

### Environment Configuration Contract (`.env.example`)
- **Backend**: `APP_ENV`, `DATABASE_URL`, `JWT_SECRET_KEY`, `JWT_ALGORITHM=HS256`, `ACCESS_TOKEN_EXPIRE_MINUTES=60`, `CORS_ORIGINS`, `MAX_TICKETS_PER_BOOKING=20`, `LOG_LEVEL=INFO`
- **Frontend**: `VITE_API_BASE_URL=/api/v1`

### CI/CD Pipeline (GitHub Actions)
1. **Backend Job**: Python 3.12 + PostgreSQL 16 service container -> `ruff check`, `mypy`, `alembic upgrade head`, `pytest --cov=app --cov-fail-under=90` (includes real Postgres concurrency tests).
2. **Frontend Job**: Node 20 -> `npm ci`, `tsc --noEmit`, `eslint`, `vitest run --coverage`.
3. **E2E Job**: Build Docker Compose stack -> `alembic upgrade head` -> seed test admin -> run `playwright test` against live containers.

---

## 9. Project Folder Structure

```text
eventra/
├── .github/
│   └── workflows/
│       └── ci.yml
├── docs/
│   ├── PROJECT_SPECIFICATION.md
│   ├── SYSTEM_ARCHITECTURE.md
│   ├── API_SPECIFICATION.md
│   ├── DATABASE_DESIGN.md
│   ├── BUSINESS_RULES.md
│   ├── TESTING_STRATEGY.md
│   └── IMPLEMENTATION_ROADMAP.md
├── prompts/                              # Exact preserved AI conversation exports (never fabricated)
├── screenshots/                          # Final UI verification screenshots
├── reports/                              # Test and quality reports
├── backend/
│   ├── migrations/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── database.py                   # Engine, SessionLocal, Base
│   │   ├── main.py                       # FastAPI factory, lifespan, exception handler registration
│   │   ├── api/
│   │   │   ├── health.py                 # /api/health & /api/ready
│   │   │   ├── auth.py
│   │   │   ├── events.py
│   │   │   └── bookings.py
│   │   ├── core/
│   │   │   ├── config.py                 # pydantic-settings
│   │   │   └── logging.py                # Structured JSON logging + request ID
│   │   ├── middleware/
│   │   │   └── request_id.py             # Request correlation middleware
│   │   ├── utils/
│   │   │   └── clock.py                  # UTC time helpers
│   │   ├── security/
│   │   │   ├── password.py               # Argon2id hash & verify
│   │   │   └── jwt.py                    # JWT create & decode
│   │   ├── exceptions/
│   │   │   ├── domain.py                 # Domain exception hierarchy
│   │   │   └── handlers.py               # FastAPI global exception handlers
│   │   ├── models/
│   │   │   ├── enums.py                  # UserRole, BookingStatus
│   │   │   ├── user.py
│   │   │   ├── event.py
│   │   │   └── booking.py
│   │   ├── schemas/
│   │   │   ├── common.py                 # PaginatedResponse, ErrorResponse
│   │   │   ├── auth.py
│   │   │   ├── event.py
│   │   │   └── booking.py
│   │   ├── repositories/
│   │   │   ├── user_repo.py
│   │   │   ├── event_repo.py
│   │   │   └── booking_repo.py
│   │   ├── services/
│   │   │   ├── auth_service.py
│   │   │   ├── event_service.py
│   │   │   └── booking_service.py
│   │   ├── dependencies/
│   │   │   ├── database.py               # get_db
│   │   │   ├── auth.py                   # get_current_user, require_admin
│   │   │   └── services.py               # Service DI providers
│   │   └── cli/
│   │       └── seed_admin.py             # Idempotent admin bootstrap CLI
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── unit/
│   │   ├── integration/
│   │   └── concurrency/
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── app/
│   │   │   ├── App.tsx
│   │   │   └── providers.tsx
│   │   ├── assets/
│   │   ├── components/
│   │   │   └── ui/
│   │   ├── features/
│   │   │   ├── auth/
│   │   │   ├── events/
│   │   │   ├── bookings/
│   │   │   └── admin/
│   │   ├── hooks/
│   │   ├── layouts/
│   │   ├── lib/
│   │   │   ├── apiClient.ts
│   │   │   └── errors.ts
│   │   ├── pages/
│   │   ├── services/
│   │   ├── styles/
│   │   ├── types/
│   │   ├── utils/
│   │   └── main.tsx
│   ├── tests/
│   │   ├── unit/
│   │   └── e2e/                          # Playwright specs
│   ├── nginx.conf
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   └── Dockerfile
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```
