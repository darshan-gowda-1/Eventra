# EVENTRA · Assigned seating edition

## Try it in a browser

Open **EVENTRA-3D.html** in Chrome or Edge. The single file includes fonts, event artwork, seat views, and the demo catalog. Local storage keeps demo reservations in the current browser. The offline edition never submits account information or payment details. Run the full project for accounts, PostgreSQL reservations and admin tools.

- Open **Cloud Architecture Summit**, pick **D4** and **D5**, then choose **View from D5**. Pan the auditorium, close the view and confirm. The price is $299.00. Open **My bookings** to print or cancel the ticket.
- Open **Final Seat Founders Roundtable**. The meeting table has one open chair, **A10**. After booking, the event shows as sold out. Cancel the booking to release A10.
- On **Eclipse World Tour**, use **3D preview** to fly over the concert and **Choose section** to return to the stadium. Choose **Floor A**, then **B5**. This fictional concert uses INR. Changing concert sections clears the current selection because prices vary by section.
- Use the plus and minus buttons to zoom, scroll the enlarged seating surface, or rotate the map. Tab to an available seat and press Space to toggle it. The chair picker and ticket wallet work without WebGL. WebGL 2 enables the rendered seat-level views. The reduced-motion preference starts the concert paused.

## Upgrade an existing installation

1. Back up PostgreSQL and rehearse the migration on a staging copy. Provision a fresh virtual environment and install the backend from its project configuration as described in README.md.
2. Stop booking writes during the upgrade. From backend, with DATABASE_URL pointing to the intended database, run `alembic upgrade head`. Check `alembic current` for `0004_numbered_seats`. This migration adds bookings.seat_numbers with an empty list for existing records. Downgrading removes the assignments, so restore a matching backup if rollback is necessary.
3. Release the API and frontend together. Older clients that send only a quantity will receive 422. From frontend run `npm ci`, then `npm run build`. The included dist folder is the web build. Keep the client and /api on the same origin, confirm the Vercel rewrite, and configure allowed origins, secure cookies and fresh server secrets. The previous deployment URLs in README.md and vercel.json belong to the existing project.
4. Run through a real customer login, a two-seat order, a second-client conflict, ticket reload, cancellation, and an admin capacity change on staging. Check backup restoration, monitoring and expected peak load before opening sales. Use the test harness only on a disposable local database. Its test credentials are public.

## How seating works

Every booking requires individual chairs. Each section holds up to 80 seats across rows A–H. The server keeps one-based numbers stable as capacity changes. Seat 31 is D1 and seat 81 is 2–A1. The short labels for section one have no prefix. For the concert, section names replace numbers. A group may reserve up to 100 chairs per request. The authenticated service preserves price snapshots in decimal currency and retains assigned numbers after cancellation.

GET /api/events/{id}/seats returns capacity, unit price, the legacy blocked prefix, and the occupied numbers. The browser refreshes the map every 15 seconds and rechecks after a conflict. Selection creates no hold. At confirmation, the service locks the event, verifies the entire selection, records the reservation and updates inventory and audit data in one transaction. The same idempotency key replays only the same seat set. Cancellation releases exactly those chairs. Capacity changes cannot remove an assigned seat.

Historical quantity-only tickets stay unnumbered. The corresponding number of seats at the beginning of the map stays unavailable. For example, 30 previously reserved places block seats 1–30. Reconcile old reservations and actual venue charts before opening a migrated event. The spatial layouts and sightlines are illustrative. Event managers can provide a poster URL. Built-in shows have local artwork, and a custom graphic is generated for unknown events without a usable image.

## Scope

No public deployment was performed. Account events use the server. Guest samples and the fictional Eclipse concert are saved on the current device. Confirmation reserves seats without collecting money. Paid sales require a payment provider, reconciliation and a tested refund process. Confirm venue plans, dates, currencies, media rights and operating policies with the organizer. Vite reports a size warning for the lazy Three.js chunk. It is requested for the stadium or for a seat preview.

## Design references

- [Studio Moross, All Points East](https://www.studiomoross.com/work/all-points-east-2018) informed the bold poster treatment. EVENTRA uses a custom three-stripe mark, ticket date stamp, electric lime and warm paper.
- [Ticketmaster interactive seat maps](https://help.ticketmaster.com/hc/en-us/articles/9786899270545-What-is-the-interactive-seat-map-and-how-do-I-use-it) informed zoom, individual seat selection and the review panel.
- [3D Digital Venue seat views](https://3ddigitalvenue.com/solutions-suite/venue-mapping/seat-view/) informed the seat-level perspective. Rendering is implemented locally in Three.js.

## Local verification on 18 December 2026

- Applied all four migrations to an empty local PostgreSQL database. All 102 backend tests passed. Separate sessions contended for a single chair with four other chairs open, and only one booking succeeded. The suite also covers 50 buyers competing for ten seats, rollback, duplicate requests and cancellation races.
- Eight frontend unit tests passed. Ruff, mypy, Oxlint, Prettier, the TypeScript production build and the offline bundle completed successfully. The test client reports a Starlette deprecation warning about httpx.
- Opened the self-contained HTML in Chromium and exercised the conference, roundtable and stadium. Verified eight distinct catalog images, ticket persistence after reload, cancellation, release of the selected numbers and operation without external requests.
- All 17 Playwright browser tests passed on the production build using Chromium and the local FastAPI harness backed by PostgreSQL. Coverage includes account login and cancellation, admin capacity changes, desktop and mobile layout, all 80 chair targets before and after rotation, the last chair, both stadium checkout sizes, camera movement, paused playback and reduced motion. No payment provider, live deployment or physical device performance test was involved.
