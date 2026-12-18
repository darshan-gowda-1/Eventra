# EVENTRA End-to-End (Playwright) Test Report

Generated: 2026-12-11
Historical Phase 9 results follow. Phase 11 re-verification on 2026-12-12: **6 Playwright tests passed**. Coverage includes customer/admin journeys, in-memory concurrent final-seat booking, mobile filters/overflow, and axe audits on Discover and the mobile filter dialog. PostgreSQL concurrency was not tested by this harness; the dedicated PostgreSQL suite remains blocked locally. See `reports/phase-review.md`.
Runner: `@playwright/test` (`channel: "chrome"`, headless Chromium/Chrome)
Target Stack: Real Vite Frontend (`http://127.0.0.1:5173`) + Real FastAPI Uvicorn Backend (`http://127.0.0.1:8000`)

---

## 1. Execution Summary

- **Command**: `npm.cmd run test:e2e` (`playwright test`)
- **Result**: **4 test blocks passed (0 failed, 0 skipped)** in `28.1s`, covering all **16 mandatory end-to-end scenarios**.
- **Prettier E2E Check**: Verified clean formatting on `e2e/eventra.spec.ts` and `playwright.config.ts` prior to final E2E run.

---

## 2. Scenario Matrix (16 / 16 Scenarios Verified)

| # | Scenario | Status | Verified Behavior |
| :-: | :--- | :---: | :--- |
| 1 | Customer registration | Passed | Registered unique customer via `/register`, validated redirect to `/login` (`POST /api/auth/register -> 201`) |
| 2 | Customer login | Passed | Authenticated newly created account (`POST /api/auth/login -> 200`), set `HttpOnly` refresh cookie |
| 3 | Event discovery | Passed | Verified editorial hero and live `Cloud Architecture Summit` rendering (`01-discover-authenticated.png`) |
| 4 | Event searching and filtering | Passed | Filtered by `Search` (`Jazz`), `Venue` (`Mumbai`), `Category` (`Music`), cleared filters (`02-explore-events.png`) |
| 5 | Event detail navigation | Passed | Navigated from Explore card to `/events/:id`, observed `50 Seats Available` |
| 6 | Successful booking | Passed | Selected 3 tickets (`$448.50`), confirmed atomic reservation (`POST /api/events/.../book -> 201`) (`03-event-details-checkout.png`) |
| 7 | Booking confirmation | Passed | Redirected to `/bookings/confirmation` showing `CONFIRMED` & `$448.50`; event seats reduced to `47` (`04-booking-confirmation.png`) |
| 8 | My Bookings | Passed | Inspected `/my-bookings`, verified booking presence & `CONFIRMED` status |
| 9 | Booking cancellation | Passed | Triggered `Cancel Booking` confirmation modal (`POST /api/bookings/.../cancel -> 200`), observed `CANCELLED` badge |
| 10 | Inventory restoration | Passed | Returned to event details and verified seats restored from `47` back to `50` |
| 11 | Admin login | Passed | Authenticated `admin@eventra.dev`, accessed `/admin/dashboard` cleanly (`05-admin-dashboard.png`) |
| 12 | Event creation | Passed | Created `E2E-SUMMIT-2027` (`60` seats, `$120.00`) on `/admin/events/new`, observed on `/admin/events` |
| 13 | Event update | Passed | Edited name to `E2E Architecture Live v2` via `/admin/events/:id/edit` and persisted change |
| 14 | Seat addition | Passed | Opened `Add Seats` modal (`+25` seats) and confirmed table row updated from `60` to `85` (`06-admin-events-table.png`) |
| 15 | Customer attempting admin access | Passed | Authenticated `CUSTOMER` navigated to `/admin/dashboard` and was redirected to `/unauthorized` (`403 Forbidden`) |
| 16 | Concurrent final-seat booking | Passed | Two independent Playwright `BrowserContext` sessions (`customer@eventra.dev` & `customer2@eventra.dev`) clicked `Confirm Booking` simultaneously on 1-seat event `LAST-SEAT-2027`: backend returned `201 Created` to winner and `409 Conflict` to loser; loser received `Only 0 seat(s) available` alert and `Sold Out` disabled button |

---

## 3. E2E Backend Harness Disclosure & Known Limitations

- Because neither Docker Desktop nor a PostgreSQL server is available locally on port `5432`, `backend/tests/e2e_server.py` booted the unmodified FastAPI application, routers, Pydantic schemas, Argon2id/JWT security, `HttpOnly` refresh cookies, and real `AuthService` / `EventService` / `BookingService` / `AdminService` wired to thread-safe `threading.RLock()`-synchronized repository implementations with copy-on-write snapshot rollback (`_uow()`).
- To execute the exact same Playwright suite against live PostgreSQL 16 (e.g., in CI or Docker Compose), set `EVENTRA_E2E_USE_POSTGRES=1` with a migrated and seeded database.

## 4. Captured Visual Verification Screenshots

All screenshots saved under `screenshots/`:
- `01-discover-authenticated.png`
- `02-explore-events.png`
- `03-event-details-checkout.png`
- `04-booking-confirmation.png`
- `05-admin-dashboard.png`
- `06-admin-events-table.png`
