# EVENTRA — Deployment Troubleshooting Guide

## 1. Render Docker & Build Issues

### Container health check fails although Render routes traffic
- **Cause**: Render assigns the listening port through `PORT`; a health check hard-coded to `8000` fails when the assigned port differs.
- **Fix**: `backend/Dockerfile` reads `PORT` for both Uvicorn and its container health check, falling back to `8000` for local use.

### `sh: 1: alembic upgrade head && ...: not found` (Exit `127`)
- **Cause**: Entering `sh -c "..."` in Render's **Docker Command** UI field causes Render to treat the quoted command string as a single binary name.
- **Fix**: Leave **Docker Command** blank in Render Settings. `backend/Dockerfile` already executes `CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-server-header"]`.

### `Dockerfile` or `COPY` Not Found During Build
- **Cause**: Render **Root Directory** or **Docker Build Context** does not match `Dockerfile Path`.
- **Fix**:
  - Using `render.yaml`: `dockerfilePath: ./backend/Dockerfile` and `dockerContext: ./backend`.
  - Using Render UI with **Root Directory** = `backend`: set **Dockerfile Path** = `Dockerfile` (not `.`) and **Docker Build Context** = `.`.

### Render `preDeployCommand` Ignored or Rejected
- **Cause**: Render Free-tier Web Services do not support `preDeployCommand`.
- **Fix**: Keep migrations in `backend/Dockerfile` `CMD` on Free tier; only use `preDeployCommand` on paid Render plans.

---

## 2. Database & Alembic Migration Issues

### `JWT_SECRET_KEY must be set to a strong >=32-byte secret in production`
- **Cause**: `APP_ENV=production` triggers strict `Settings` validation (`app/core/config.py`) during `alembic upgrade head` and FastAPI startup.
- **Fix**: Ensure `JWT_SECRET_KEY` is generated (≥ 32 bytes, not containing `change_me` or `replace_with`).

### `CORS_ORIGINS must explicitly list trusted origins and never use '*' in production`
- **Cause**: Wildcard `*` is rejected in production mode.
- **Fix**: Set `CORS_ORIGINS` to explicit `https://` origins (comma-separated or JSON array), e.g. `https://eventra-dusky-one.vercel.app`.

### PostgreSQL Connection Refused / SSL Errors
- **Cause**: Wrong `DATABASE_URL` (using localhost fallback) or missing SSL on external Postgres.
- **Fix**: Use Render's **Internal Database URL** for same-region Render Postgres, or append `?sslmode=require` for external managed Postgres. `app/core/config.py` automatically converts `postgres://` and `postgresql://` to `postgresql+psycopg://`.

---

## 3. Vercel Proxy, CORS & Authentication Cookie Issues

### `/api/*` Returns `index.html` (`200 OK` HTML Instead of JSON)
- **Cause**: The SPA catch-all rewrite ran before `/api/:path*`, or `frontend/vercel.json` is missing the API rewrite.
- **Fix**: Ensure `{ "source": "/api/:path*", "destination": "https://<render-api>/api/:path*" }` appears **before** `{ "source": "/((?!api/).*)", "destination": "/index.html" }` in `frontend/vercel.json`.

### `403 CSRF_ORIGIN_MISMATCH` on Login, Refresh, or Logout
- **Cause**: `_verify_cookie_csrf_origin()` in `backend/app/api/auth.py` checks `Origin` / `Referer` against `CORS_ORIGINS` in production.
- **Fix**: Add the exact Vercel URL (`https://<your-vercel-domain>`) to `CORS_ORIGINS` on Render and redeploy/restart `eventra-api`.

### Session Lost on Page Reload (`401` from `/api/auth/refresh`)
- **Cause**: Frontend calling `https://...onrender.com` directly across domains with `SameSite=Lax` cookies, or `COOKIE_SECURE=true` over plain HTTP.
- **Fix**: Keep `VITE_API_BASE_URL=/api` on Vercel so requests stay same-origin via `frontend/vercel.json` rewrites over HTTPS.

### `Cannot find module '@/lib/apiClient'` on Vercel Linux Build
- **Cause**: Unanchored `lib/` in `.gitignore` previously ignored `frontend/src/lib/`.
- **Fix**: Already resolved in `.gitignore` (`/lib/`, `backend/lib/`) and tracked in `frontend/src/lib/`.

### External Reviewers See Vercel Login Screen
- **Cause**: Vercel Team Deployment Protection (`ssoProtection`) defaults to `all_except_custom_domains`.
- **Fix**: Set **Deployment Protection → Only Preview Deployments** (`preview`) in Vercel Project Settings.
