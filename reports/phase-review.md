# Phase 11 Frontend Design and Engineering Review

Review date: 2026-12-12
Status: **IN PROGRESS — NOT APPROVED / NOT COMPLETE**

## Scope reviewed

Reviewed all tracked and newly added working-tree changes for the EVENTRA frontend design brief, associated backend changes for booking-period filtering and public authentication responses, tests, dependencies, screenshots, and documentation. The implementation preserves the React/Vite frontend, FastAPI modular monolith, service/repository boundaries, real API data, and the PostgreSQL transaction/locking design. No commit was made; `.git` is read-only in this workspace.

## Implemented and verified

- Editorial homepage with EVENTRA Orbit 3D hero, accessible static SVG fallback, lazy loading, runtime WebGL check, reduced-motion and mobile fallback.
- Responsive event search/filter UI, mobile dialog, server-backed query filters and pagination; accessible focus management and labels.
- Event details and booking controls remain API-backed; booking period tabs query server-side filters before pagination.
- Public navigation/footer links for implemented routes; customer and admin flows continue to use real APIs.
- Public registration cannot self-assign ADMIN; refresh token is returned only through the HttpOnly cookie, not JSON.
- Dependency updates removed reported npm and Python package findings; API and architecture docs updated.
- New tests were observed failing before their corresponding feature implementations for homepage discovery, mobile filters, and booking periods. Historical TDD gaps remain documented in `reports/coverage-summary.md`; no historical Git history was rewritten.

## Actual verification results

| Check | Result |
| --- | --- |
| Backend non-PostgreSQL tests | **87 passed, 4 deselected** |
| PostgreSQL-only schema/transaction/concurrency tests | **Not run**: local PostgreSQL at `localhost:5432` refused connection |
| Ruff lint | Passed |
| Ruff format | Passed; 77 files already formatted |
| Mypy | Passed; 53 source files, no issues |
| `pip check` | Passed; no broken requirements |
| `pip-audit` | Passed; no known vulnerabilities in installed dependencies after pytest 9.2.0 upgrade (local editable package excluded) |
| Frontend Vitest | **36 passed across 8 files** |
| ESLint, TypeScript, Prettier | Passed |
| `npm audit` | Passed; 0 vulnerabilities |
| Production build | Passed |
| Playwright | **6 passed**; customer and admin journeys, concurrent one-seat booking in the in-memory harness, mobile filter behavior, viewport overflow and axe checks |
| `git diff --check` | Passed; only Git line-ending normalization warnings |

Playwright’s concurrency scenario runs the thread-safe in-memory E2E harness. It does not verify PostgreSQL row locks. The PostgreSQL suite is a remaining database verification requirement.

## Findings and remaining acceptance items

1. **PostgreSQL behavior is not verified locally.** Run the PostgreSQL-specific suite against PostgreSQL 16/CI before asserting transaction, constraint, and `SELECT ... FOR UPDATE` correctness for this phase.
2. **Footer legal/contact content is not complete.** The brief calls for Contact, Terms, and Privacy. This repository does not provide approved legal copy or a support contact, so those links were not populated with invented or placeholder information.
3. **Bundle-size advisory.** The lazy Orbit chunk is approximately 906 kB uncompressed / 249 kB gzip, and Vite reports a chunk-size warning. It is not downloaded on mobile/static fallback, but desktop transfer and parse cost should be reviewed against the production performance budget.
4. **TDD commit sequence cannot be recorded in this workspace.** Tests were run RED before implementation for the new behavior, but `.git` is read-only. No commit sequence or AI co-author trailers were fabricated. No prompt export was added.
5. **Accessibility evidence is scoped.** Playwright axe checks passed on Discover and the mobile filter dialog; this is not a full WCAG audit across every route and viewport.

## Completion decision

The requested implementation and automated checks are substantially complete, but the phase is **not declared complete**. PostgreSQL verification, canonical footer content, the desktop Orbit bundle budget, and the required TDD commit record remain unresolved. Do not advance to the next phase until the user reviews this report and approves the current phase.
