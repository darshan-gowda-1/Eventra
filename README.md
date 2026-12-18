# EVENTRA — Event Ticket Booking System

Event Ticket Booking System built for the **Incubyte Software Craftsperson Apprenticeship** assessment.

---

## Try the new frontend

Open **EVENTRA-3D.html** in a current desktop browser for a standalone demo. Choose **3D preview** for the guided concert, or **Select seats** for the seating map. The guest catalog and stadium simulation work offline. See [the frontend guide](frontend/README.md) for source setup, the test server and deployment checks.

## 1. Project Overview

**EVENTRA** is a full-stack modular monolith combining a **FastAPI + SQLAlchemy 2 + PostgreSQL** backend (`backend/`) with a **React + Vite + TypeScript + Tailwind CSS** frontend (`frontend/`).

- **Existing Vercel URL (prior version)**: `https://frontend-nu-seven-12.vercel.app`
- **Existing Render URL**: `https://eventra-api-g3qu.onrender.com`
- **GitHub Repository**: `https://github.com/darshan-gowda-1/Eventra`

---

## 2. Problem Statement

When multiple buyers try to reserve the final remaining seats of an event simultaneously, naive read-then-write updates cause race conditions, oversold venues, and inconsistent booking records. EVENTRA addresses this with PostgreSQL row-level locking (`SELECT ... FOR UPDATE`), idempotent booking requests, immutable decimal price snapshots, and atomic seat restoration on pre-start cancellation.

---

## 3. Main Functionality

- **Authentication**: Registration (Argon2id password hashing + strict password policy), login with short-lived JWT access tokens held in React memory, `HttpOnly; SameSite=Lax; Secure` refresh-token rotation cookies, CSRF `Origin` validation, and auth rate limiting.
- **Event Discovery**: Paginated upcoming event listings, search by name/venue, category filtering, and live seat availability. *(Note: when the live database has no seeded events, the current frontend falls back to an eight-event curated catalog in `frontend/src/lib/catalog.ts`.)*
- **Numbered seating**. Choose chairs in the interactive 3D map, preview the sightline and confirm a reservation. The seven-section stadium demo uses four INR price tiers. Read [RELEASE.md](RELEASE.md) before upgrading.
- **Booking Engine & Cancellation**: Atomic `POST /api/events/{event_id}/book` with `Idempotency-Key` replay safety, owner-only pre-start cancellation (`POST /api/bookings/{booking_id}/cancel`), and atomic seat restoration.
- **Admin Backend API**: Protected admin endpoints for event CRUD, seat additions, bookings ledger, and immutable `audit_logs` (`backend/app/api/admin.py`).

---

## 4. Technology Stack

- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2, psycopg 3, Alembic, Pydantic v2, Argon2id (`argon2-cffi`), PyJWT, pytest.
- **Database**: PostgreSQL 16 (production via Render `eventra-db`).
- **Frontend**: React 19, Three.js, Vite 8, TypeScript, Tailwind CSS v3, TanStack Query, React Router v7, React Hook Form, Zod, Phosphor Icons.
- **Deployment**: Vercel (`frontend/vercel.json` proxying `/api/:path*` to Render) + Render Docker Web Service (`render.yaml`).

---

## 5. Architecture

```mermaid
flowchart LR
    User["Browser (React + Vite SPA)"] -->|HTTPS Same-Origin /api/*| Vercel["Vercel Edge & Static SPA (frontend/)"]
    Vercel -->|/api/:path* Proxy Rewrite| Render["Render Docker Web Service (eventra-api-g3qu.onrender.com)"]
    Render -->|SQLAlchemy 2 + psycopg3| PG[("PostgreSQL 16 (eventra-db)")]
```

The backend follows a layered modular monolith:
- `backend/app/api/`: HTTP transport, routing, and request/response schema mapping.
- `backend/app/services/`: Business rules, authorization checks, transactions, and locking order.
- `backend/app/repositories/`: SQLAlchemy persistence queries.
- `backend/app/models/`: ORM models (`User`, `Event`, `Booking`, `RefreshTokenSession`, `AuditLog`).

---

## 6. Database Design

Core tables defined in `backend/app/models/` and managed via Alembic migrations:
- `users`: `id` (UUID PK), `full_name`, `email` (unique), `password_hash`, `role` (`CUSTOMER` | `ADMIN`), timestamps.
- `events`: `id` (UUID PK), `event_code` (unique), `name`, `description`, `venue`, `category`, `start_datetime`, `end_datetime`, `ticket_price` (`NUMERIC(10, 2)`), `total_seats`, `available_seats`, `image_url`, timestamps.
- `bookings`: `id` (UUID PK), `booking_reference` (unique), `user_id` (FK), `event_id` (FK), `seat_numbers`, `ticket_quantity`, `unit_price` (`NUMERIC(10, 2)`), `total_price` (`NUMERIC(10, 2)`), `status` (`CONFIRMED` | `CANCELLED`), `booked_at`, `cancelled_at`, `idempotency_key`.
- `refresh_token_sessions`: Persisted refresh token rotation and revocation records.
- `audit_logs`: Immutable administrative action log.

---

## 7. API Endpoint Documentation

All routes are mounted under `API_PREFIX=/api` (see `docs/API_SPECIFICATION.md`):

- **Health**:
  - `GET /api/health` — Liveness probe.
  - `GET /api/ready` — Readiness probe (verifies database connectivity).
- **Authentication** (`/api/auth`):
  - `POST /api/auth/register` — Register customer (`full_name`, `email`, `password`).
  - `POST /api/auth/login` — Issue JWT access token + `HttpOnly` refresh cookie.
  - `POST /api/auth/refresh` — Rotate refresh token (CSRF origin checked).
  - `POST /api/auth/logout` — Revoke refresh token and clear cookie.
  - `GET /api/auth/me` — Current authenticated user profile.
- **Events** (`/api/events`):
  - `GET /api/events` & `GET /api/events/search` — Paginated upcoming events (`name`, `venue`, `category`, `page`, `page_size`).
  - `GET /api/events/{event_id}` — Single event details.
  - `POST /api/events` / `PUT /api/events/{event_id}` / `DELETE /api/events/{event_id}` — Admin-only CRUD.
  - `POST /api/events/{event_id}/seats` — Admin-only seat addition.
- **Bookings**:
  - `POST /api/events/{event_id}/book` — Atomic booking (`{ "tickets": 2, "seat_numbers": [31, 32] }`, optional `Idempotency-Key` header).
  - `POST /api/bookings/{booking_id}/cancel` — Owner-only pre-start cancellation and seat restoration.
  - `GET /api/bookings/me` — Paginated bookings for the authenticated user.
- **Admin** (`/api/admin`): Dashboard metrics, bookings ledger, and audit logs.

---

## 8. Business Rules

1. Monetary values use `Decimal` (`NUMERIC(10, 2)`) and snapshot `unit_price` at booking time.
2. Timestamps are stored as timezone-aware UTC (`TIMESTAMPTZ`).
3. Booking and cancellation lock rows in canonical order (`events -> bookings`) with `SELECT ... FOR UPDATE`.
4. Bookings cannot exceed `available_seats` or occur after `start_datetime`.
5. Only the booking owner can cancel a `CONFIRMED` booking before `start_datetime`; duplicate cancellations are rejected.
6. Public registration cannot assign `ADMIN` role.
7. Passwords require ≥ 8 characters with uppercase, lowercase, digit, and special character.

---

## 9. Local Installation

```powershell
# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm.cmd ci
npm.cmd run dev
```

Frontend runs at `http://localhost:5173` and proxies `/api` to `http://localhost:8000`.

---

## 10. Docker Setup

`backend/Dockerfile` packages the FastAPI backend, runs Alembic migrations on startup, and binds `$PORT`. Refer to `docs/DEPLOYMENT_GUIDE.md` and `render.yaml` for container configuration.

---

## 11. Environment Variables

Key backend variables (see `render.yaml` and `backend/app/core/config.py`):
- `APP_NAME` (`EVENTRA`)
- `APP_ENV` (`development` | `production`)
- `API_PREFIX` (`/api`)
- `DATABASE_URL` (PostgreSQL connection string)
- `JWT_SECRET_KEY` (secret string, never commit)
- `JWT_ALGORITHM` (`HS256`)
- `ACCESS_TOKEN_EXPIRE_MINUTES` (`15`)
- `REFRESH_TOKEN_EXPIRE_DAYS` (`7`)
- `COOKIE_SECURE` (`true` in production)
- `CORS_ORIGINS` (comma-separated allowed HTTPS origins)

---

## 12. Migration Instructions

```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
```

---

## 13. Development Commands

```powershell
# Backend tests
cd backend
.\.venv\Scripts\pytest.exe -q --tb=short

# Frontend dev & build
cd frontend
npm.cmd run dev
npm.cmd run build
```

---

## 14. Testing Instructions

- **Backend unit & API integration tests**: Run `.\.venv\Scripts\pytest.exe -q --tb=short` inside `backend/`.
- **PostgreSQL concurrency & constraint tests**: Require a running PostgreSQL 16 server on `localhost:5432` before running `tests/integration/*_postgres.py`.
- **Frontend build check**: Run `npm.cmd run build` (`tsc -b && vite build`) inside `frontend/`.

---

## 15. Verification

See [the release notes](RELEASE.md) for checks on this version. Reports and planning notes under the original project folders describe previous revisions.

## 16. Interactive preview

The standalone file in this package contains the guest version, fonts and artwork. Run `npm run build:offline` in the frontend folder to rebuild it from source.

## 17. Security Decisions

- Argon2id password hashing and strict password policy (`RegisterRequest`).
- Short-lived JWT access tokens stored in memory (not `localStorage`).
- `HttpOnly; SameSite=Lax; Secure` refresh token cookies with server-side session rotation and revocation.
- CSRF `Origin` validation on cookie-authenticated `POST /api/auth/refresh` and `POST /api/auth/logout`.
- Security response headers (`SecurityHeadersMiddleware`) and request ID correlation (`RequestIdMiddleware`).
- No secrets committed; `JWT_SECRET_KEY` and `DATABASE_URL` are provided via environment variables.

---

## 18. Deployment Instructions

- **Backend (Render)**: Configured in `render.yaml` (`eventra-api` Docker service + `eventra-db` PostgreSQL 16). Live URL: `https://eventra-api-g3qu.onrender.com`. Ensure `CORS_ORIGINS` includes `https://frontend-nu-seven-12.vercel.app`.
- **Frontend (Vercel)**: Configured in `frontend/vercel.json` to proxy `/api/:path*` to `https://eventra-api-g3qu.onrender.com/api/:path*` and fall back `/((?!api/).*)` to `/index.html`. Deployed at `https://frontend-nu-seven-12.vercel.app`.

```powershell
cd frontend
npx vercel --prod
```

---

## 19. Project Structure

```text
.
├── backend/                  # FastAPI modular monolith + Alembic + pytest
│   ├── app/
│   │   ├── api/              # Routers: auth, events, bookings, admin, health
│   │   ├── core/             # Config, logging, security, rate limiting
│   │   ├── dependencies/     # FastAPI auth & service DI
│   │   ├── exceptions/       # Domain errors & unified JSON handlers
│   │   ├── models/           # SQLAlchemy 2 ORM models
│   │   ├── repositories/     # Persistence queries
│   │   ├── schemas/          # Pydantic v2 contracts
│   │   └── services/         # Business logic & transactions
│   └── tests/                # Unit & integration tests (100 collected)
├── docs/                     # Architecture, API spec, security, checklist
├── frontend/                 # React + Vite + TS + Tailwind SPA
│   ├── public/               # favicon.svg, WebP artwork and font licenses
│   ├── src/
│   │   ├── components/       # Navbar, Footer, animations, interactive widgets
│   │   ├── lib/              # api.ts, auth.tsx, catalog.ts
│   │   └── pages/            # Landing, Events, EventDetail+Checkout, Bookings, Login, Legal, 404
│   └── vercel.json           # Render API proxy + SPA rewrite
├── prompts/                  # Project prompts (private logs excluded)
├── render.yaml               # Render blueprint
└── README.md                 # This document
```

---

## 20. Engineering Decisions

- **Modular monolith**: Clear separation of `api/`, `services/`, and `repositories/` keeps business logic testable without premature microservice overhead.
- **Same-origin API proxy**: `frontend/vercel.json` rewrites `/api/:path*` to Render so `HttpOnly; SameSite=Lax` refresh cookies remain first-party.
- **Unified error envelope**: Backend returns `{ error: { code, message, details, request_id, timestamp } }`, parsed consistently by `frontend/src/lib/api.ts`.

---

## 21. Known limitations

The stadium represents a fictional performance. Its seat views do not certify sight lines in the real venue. Account reservations save exact assigned seats on the server. The fictional stadium uses separate browser-local seat data. Demo tickets stay on this browser. The project has no payment processor.

## 22. Before a commercial launch

Connect a verified inventory and seating plan, integrate and test a payment provider, and review the event images and operational settings with the venue. Confirm the intended API URL, cookies, migrations, database backups and cancellation rules in staging.

## Assigned seating revision

OpenAI Codex assisted with the discovery UI, 3D venue, guest wallet, performance changes, tests and offline build. The server now implements transactional numbered seating. Apply migration 0004 before upgrading clients.

## Original author’s AI usage notes from the earlier revision

### AI Tools Used
- **Antigravity (Google DeepMind coding assistant)** — used directly inside the IDE for inspection, code edits, builds, test execution, Vercel deployment, and documentation.

### How AI Assisted
- **Architectural brainstorming**: Evaluated frontend layout systems (landing-page design rules, two-layer color tokens, UI/UX design system generator, and cinematic nocturnal editorial layout) and mapped the Vercel-to-Render `/api/:path*` proxy pattern.
- **Test-case design**: Existing backend test suites (`backend/tests/`) cover auth, schemas, bookings, concurrency, and deployment config; AI ran the suite and reported exact pass/fail/error counts.
- **Debugging**: Identified and fixed five real contract mismatches between the redesigned frontend and FastAPI backend: `/api/v1` vs `/api` prefix, `{ detail }` vs `{ error: { code, message, details } }` error shape, `POST /api/bookings` vs `POST /api/events/{id}/book` (`{ tickets }`), `PaginatedResponse` shape for `/api/bookings/me`, and the wrong Render URL (`eventra-api.onrender.com` vs `eventra-api-g3qu.onrender.com`) causing `502` responses.
- **Code review**: Audited `git status`, `backend/app/main.py`, routers, schemas, and `frontend/src/lib/api.ts` to verify types, build output, and secret hygiene.
- **Documentation**: Generated this `README.md` and `docs/FINAL_ASSESSMENT_CHECKLIST.md` strictly from verified tool outputs and repository state.

### Decisions Made or Validated Manually
- Replacing the previous frontend with a redesigned frontend.
- Providing the exact live Render service URL (`https://eventra-api-g3qu.onrender.com`).
- Approving the Vercel CLI device login in the browser.
- Requesting the cinematic editorial direction, removal of technical subtitle copy on `/events`, and the addition of a checkout/payment section.

### What Was Learned
- Reading backend routers and Pydantic schemas directly before writing frontend API clients prevents silent prefix and payload mismatches.
- On Windows PowerShell with restricted execution policies, `npm.cmd` and `npx.cmd` are required instead of `npm.ps1`.
- Replacing a frontend directory completely removes existing Admin pages, Vitest tests, Playwright E2E tests, and screenshot artifacts unless preserved separately.

### Limitations & Mistakes in AI-Generated Suggestions
- **Initial API contract mismatch**: The newly created `frontend/src/lib/api.ts` initially assumed `/api/v1`, flat array booking responses, and `POST /api/bookings` without first reading the existing FastAPI routers.
- **Placeholder Render URL**: `frontend/vercel.json` initially used `https://eventra-api.onrender.com` from `render.yaml` instead of the actual live Render URL `https://eventra-api-g3qu.onrender.com`, which caused `502` errors until corrected by the user.
- **Simulated payment & local fallback**: Because the live Render DB had no seeded events and no payment gateway credentials exist, the checkout flow simulates payment and stores curated bookings in `localStorage`.
- **No fabricated verification**: Outbound HTTPS checks in the sandbox returned `SEC_E_UNTRUSTED_ROOT`, so live backend DB readiness could not be asserted directly by the agent.
