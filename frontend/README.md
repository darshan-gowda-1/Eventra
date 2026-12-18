# EVENTRA frontend

Open `EVENTRA-3D.html` in Chrome or Edge from the extracted project folder to try discovery, search, the stadium and guest tickets. The preview runs offline. Local storage and WebGL permissions depend on the browser. If WebGL 2 is unavailable, section buttons and the simulated seat view remain available.

## Develop

Use Node.js 22.12+ or Node.js 24 and npm. From this folder, run the following commands.

```sh
npm ci
npm run dev
```

Open http://localhost:5173. The dev server forwards /api to FastAPI on port 8000. The guest catalog still works without a server. For a local account test, start the disposable API harness from the backend folder with Python 3.12 and a fresh virtual environment.

```sh
python -m pip install -e ".[dev]"
python -m tests.e2e_server
```

The harness uses in-memory repositories by default. Never expose the harness or the seeded test accounts publicly. For PostgreSQL setup, follow the root README and deployment guide.

## Verify and package

```sh
npm run typecheck
npm run lint
npm run format:check
npm test
npm run build
npx playwright install chromium
npm run test:e2e
npm run build:offline
```

Run the account test against the disposable API only. Set EVENTRA_HARNESS=1 in the frontend terminal with the harness running. Set CHROMIUM_PATH to use an existing Chromium executable instead of the Playwright installation. The production build is emitted to dist. The separate offline build creates the single HTML file in the project root.

## Screens and behavior

- / and /discover share the new featured show, with manual previous and next controls. Use the search icon for event and venue filters.
- /stadium?tour=1 follows a closed camera path over the audience. Choose section blends back to the seat map. /stadium opens the map directly. Drag or use the rotation controls, pick a section, then select a seat to see the view. The concert uses sample INR prices and seven separate seating sections. Confirming creates a browser-local demo ticket. All other events use the same chair picker with a generated 3D auditorium.
- /events shows the authenticated catalog when available. Guests and accounts with an empty catalog see the sample listings. Account API errors surface a retry control. Filters apply to the loaded events. Use Load more events for later pages.
- /saved stores hearts per browser and user. /bookings shows guest demo tickets or the signed-in user's reservations. Sample shows repeat annually and never affect server inventory. USD catalog prices follow the supplied app.
- /admin and /admin/events remain restricted to admins. Use the FastAPI server for authentication, capacity and booking changes.

## Rendering

The home scene combines the supplied stadium artwork with additive lighting, sparks and audience lights. The lazy-loaded Three.js venue renders seats, risers, spectators, screens, lighting and confetti in 3D. It caps resolution and skips queued frames on slower GPUs. Reduced motion starts playback paused. The local Anton and Inter fonts include their licenses in public/licenses.

## Release checks

Use dist for web deployment and preserve same-origin /api proxying. Confirm the existing Vercel rewrite points at your intended backend. Set approved origins and secure cookies, provision fresh secrets, apply migrations and test PostgreSQL concurrency. Validate asset rights, event details, currency and seat inventory before accepting reservations. Server reservations include assigned seat numbers. Payment processing and surveyed venue geometry are outside this build. The offline file is for demonstrations only.
