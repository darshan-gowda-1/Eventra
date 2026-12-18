# EVENTRA — Project Specification & Architectural Context

## Vision
EVENTRA is a production-quality Event Ticket Booking System built for the Incubyte Software Craftsperson Apprenticeship assessment. It demonstrates clean modular monolithic architecture, SOLID principles, strict Test-Driven Development (RED-GREEN-REFACTOR), database-enforced concurrency safety, and polished full-stack UX.

## Technology Stack
- **Backend**: Python 3.12+, FastAPI, PostgreSQL 16, SQLAlchemy 2.0, Alembic, Pydantic v2, PyJWT, `pwdlib[argon2]` (`argon2-cffi`), Pytest, HTTPX
- **Frontend**: React 18+, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, React Hook Form, Zod, Framer Motion, Lucide React, Vitest, React Testing Library, Playwright
- **Infrastructure**: Docker, Docker Compose, GitHub Actions, environment-based configuration (`pydantic-settings`)

## Architecture Decisions
- **Modular Monolith** with strict layering (`routers -> dependencies -> services -> repositories -> models`) and domain isolation (`auth`, `events`, `bookings`).
- **Concurrency Safety**: PostgreSQL row-level pessimistic locking (`SELECT ... FOR UPDATE`) combined with `CHECK` constraints (`available_seats >= 0`, `available_seats <= total_seats`) inside explicit database transactions.
- **Monetary & Temporal Integrity**: `NUMERIC(10, 2)` / `Decimal` for all prices and totals (never floats); `TIMESTAMPTZ` UTC timestamps everywhere.
- **Zero Application Code in Phase 1/2**: Specification and architecture artifacts are authored in `docs/` before any application code is written.

## Constraints
- Strict TDD sequence preserved in Git history (no squashing).
- AI conversation history preserved in `prompts/` (never fabricated).
- AI co-author trailers on AI-assisted commits.
- No hardcoded secrets; no in-memory database substitutes for production/concurrency verification.
