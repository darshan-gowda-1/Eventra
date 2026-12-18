# EVENTRA — Production Deployment Guide (Vercel + Render + PostgreSQL)

## 1. Target Architecture

EVENTRA deploys as a clean two-tier production stack with a single-origin browser surface:

| Layer | Provider | Root / Context | Key Configuration |
| :--- | :--- | :--- | :--- |
| **Frontend SPA** | **Vercel** | `frontend/` (`vite`) | `npm ci`, `npm run build`, output `dist`, `VITE_API_BASE_URL=/api`, `/api/:path*` proxy rewrite in `frontend/vercel.json` |
| **Backend API** | **Render** | `./backend` (`docker`) | `./backend/Dockerfile`, health check `/api/ready`, idempotent startup migration `alembic upgrade head` |
| **Database** | **Render PostgreSQL** | Managed PostgreSQL 16 | `eventra-db` injected via `DATABASE_URL` (`postgresql://` normalized to `postgresql+psycopg://` in `app/core/config.py`) |
| **CI/CD** | **GitHub Actions** | `.github/workflows/ci.yml` | Secret hygiene, `ruff`, `mypy`, PostgreSQL 16 `pytest`, `pip-audit`, `tsc`, `eslint`, `vitest`, `vite build` |

---

## 2. Why Same-Origin Vercel Proxy (`/api/:path*`)?

EVENTRA holds short-lived JWT access tokens in React memory (`AuthProvider.tsx`) and persists sessions via an `HttpOnly; SameSite=Lax; Secure` refresh-token cookie scoped to `Path=/api/auth`.
- Keeping `VITE_API_BASE_URL=/api` makes every browser API call same-origin against the Vercel domain.
- `frontend/vercel.json` proxies `/api/:path*` directly to `https://<your-render-service>.onrender.com/api/:path*` **before** the `/((?!api/).*)` → `/index.html` SPA fallback.
- Because the browser never talks directly to `.onrender.com`, `Set-Cookie` and `Cookie` headers remain first-party, and `CORS_ORIGINS` + `_verify_cookie_csrf_origin()` validate the exact Vercel `https://` origin.

---

## 3. Step 1 — Deploy Backend & PostgreSQL on Render

### Option A: Blueprint Deploy (`render.yaml`)
1. Open [Render Blueprints](https://dashboard.render.com/blueprints) → **New Blueprint Instance**.
2. Connect GitHub repository **`darshan-gowda-1/Eventra`** (`main` branch).
3. Render reads root `render.yaml` and provisions:
   - **`eventra-db`**: Managed PostgreSQL 16 (`free`).
   - **`eventra-api`**: Docker Web Service using `dockerfilePath: ./backend/Dockerfile` and `dockerContext: ./backend`, with `healthCheckPath: /api/ready` and auto-generated `JWT_SECRET_KEY`.
4. Confirm `CORS_ORIGINS` includes your exact Vercel production URL(s) (comma-separated, no `*`), e.g.:
   `https://eventra-dusky-one.vercel.app,https://eventra-darshan-f3da.vercel.app`

### Option B: Manual Render Setup
1. **Create PostgreSQL**: New **Postgres** (`eventra-db`, DB `eventra_db`, User `eventra`, Version `16`, Plan `Free`). Copy its **Internal Database URL**.
2. **Create Web Service**: New **Web Service** → `darshan-gowda-1/Eventra` (`main`):
   - **Runtime**: `Docker`
   - **Root Directory**: `backend`
   - **Dockerfile Path**: `Dockerfile`
   - **Docker Command**: *(leave blank — `backend/Dockerfile` runs `alembic upgrade head` and binds `${PORT:-8000}`)*
   - **Health Check Path**: `/api/ready`
   - **Environment Variables**:
     - `APP_NAME=EVENTRA`
     - `APP_ENV=production`
     - `LOG_LEVEL=INFO`
     - `API_PREFIX=/api`
     - `DATABASE_URL=<Internal Database URL>`
     - `JWT_SECRET_KEY=<Click Generate (>= 32 bytes)>`
     - `JWT_ALGORITHM=HS256`
     - `ACCESS_TOKEN_EXPIRE_MINUTES=15`
     - `REFRESH_TOKEN_EXPIRE_DAYS=7`
     - `COOKIE_SECURE=true`
     - `CORS_ORIGINS=https://eventra-dusky-one.vercel.app,https://eventra-darshan-f3da.vercel.app`

---

## 4. Database Migrations Strategy

- **Free Tier (`backend/Dockerfile`)**: Runs `alembic upgrade head` before `exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-server-header`. Alembic migrations (`0001`–`0003`) are idempotent (`alembic_version` tracks applied revisions).
- **Paid Render Tier**: If upgrading above `plan: free`, you may move `alembic upgrade head` into Render's `preDeployCommand` so migrations run once per release before traffic shifts.
- **Vercel**: Never run backend migrations during Vercel frontend builds.

---

## 5. Step 2 — Configure & Deploy Frontend on Vercel

1. Update `frontend/vercel.json` so `/api/:path*` points to your live Render backend URL:
   ```json
   {
     "$schema": "https://openapi.vercel.sh/vercel.json",
     "rewrites": [
       {
         "source": "/api/:path*",
         "destination": "https://YOUR-RENDER-SERVICE.onrender.com/api/:path*"
       },
       {
         "source": "/((?!api/).*)",
         "destination": "/index.html"
       }
     ]
   }
   ```
2. In Vercel Project Settings (`eventra`):
   - **Root Directory**: `frontend`
   - **Framework Preset**: `Vite`
   - **Install Command**: `npm ci`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
   - **Environment Variable**: `VITE_API_BASE_URL=/api`
   - **Deployment Protection**: Set to **Preview only** (so production is publicly accessible to reviewers).
3. Deploy `main` to Vercel Production.

---

## 6. Post-Deployment Verification Checklist

1. **Render Liveness & Readiness**:
   - `GET https://<render-api>/api/health` → `200 OK` (`{"status":"ok","environment":"production"}`)
   - `GET https://<render-api>/api/ready` → `200 OK` (`{"status":"ready","database":"connected"}`)
2. **Vercel Frontend & Reverse Proxy**:
   - `GET https://<vercel-domain>/` → `200 OK` (React SPA loads)
   - `GET https://<vercel-domain>/api/ready` → `200 OK` (proxied from Vercel to Render)
3. **Auth, Cookie & CSRF End-to-End (Real Browser)**:
   - Register a customer via `/register` → `201 Created`
   - Log in via `/login` → `200 OK`, `Set-Cookie: eventra_refresh_token=...; HttpOnly; SameSite=Lax; Secure; Path=/api/auth`
   - Reload browser page → `POST /api/auth/refresh` succeeds (`200 OK`) and restores session without storing JWTs in `localStorage`
   - Sign out → `POST /api/auth/logout` revokes refresh session and clears cookie
