# EVENTRA — API Specification

> **Base URL**: `/api/v1`  
> **Media Type**: `application/json`  
> **Authentication**: `Authorization: Bearer <JWT>`  
> **Timestamps**: ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`)  
> **Monetary Values**: String-encoded 2-decimal `Decimal` in responses (e.g., `"49.99"`) to eliminate IEEE-754 float precision loss in JSON consumers; requests accept decimal string or number validated to `<= 2` decimal places.

---

## 1. Common Contracts

### 1.1 Pagination Response Wrapper
```json
{
  "items": [],
  "total": 42,
  "page": 1,
  "page_size": 12,
  "total_pages": 4
}
```
- `page`: `int >= 1` (default `1`)
- `page_size`: `int` between `1` and `100` (default `12`)

### 1.2 Standard Error Response
```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable explanation.",
    "details": {},
    "request_id": "req_7f8c2a1b",
    "timestamp": "2026-12-11T10:15:30Z"
  }
}
```

---

## 2. Health & Readiness Endpoints

### `GET /api/health`
- **Auth**: Public
- **Purpose**: Liveness check confirming the FastAPI process is responsive.
- **Response `200 OK`**:
```json
{
  "status": "ok",
  "service": "EVENTRA",
  "environment": "development",
  "timestamp": "2026-12-11T10:15:30Z"
}
```

### `GET /api/ready`
- **Auth**: Public
- **Purpose**: Readiness check verifying live PostgreSQL connectivity (`SELECT 1`).
- **Response `200 OK`**:
```json
{
  "status": "ready",
  "database": "connected",
  "timestamp": "2026-12-11T10:15:30Z"
}
```
- **Response `503 Service Unavailable`**: Returned if database ping fails.

---

## 3. Authentication Endpoints

### 3.1 `POST /api/auth/register` (`FR-01`)
- **Auth**: Public (Rate-limited)
- **Request Body** (`extra="forbid"`, role cannot be supplied):
```json
{
  "full_name": "Aarav Mehta",
  "email": "Aarav.Mehta@Example.com",
  "password": "StrongPassword!2026"
}
```
- **Validation**:
  - `full_name`: trimmed, 2–150 non-whitespace chars
  - `email`: valid email, normalized to lowercase
  - `password`: 8–128 chars, at least 1 uppercase, 1 lowercase, 1 digit, and 1 special character
- **Response `201 Created`** (`role` always defaults to `CUSTOMER`):
```json
{
  "id": "8a4f2c10-1234-4abc-9def-0123456789ab",
  "full_name": "Aarav Mehta",
  "email": "aarav.mehta@example.com",
  "role": "CUSTOMER",
  "created_at": "2026-12-11T10:16:00Z"
}
```
- **Errors**: `409 Conflict` (`EMAIL_ALREADY_EXISTS`), `422 Unprocessable Entity` (`VALIDATION_ERROR`), `429 Too Many Requests` (`RATE_LIMIT_EXCEEDED`).

---

### 3.2 `POST /api/auth/login` (`FR-01`, `FR-02`)
- **Auth**: Public (Rate-limited)
- **Request Body**:
```json
{
  "email": "aarav.mehta@example.com",
  "password": "StrongPassword!2026"
}
```
- **Response `200 OK`**:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 900,
  "user": {
    "id": "8a4f2c10-1234-4abc-9def-0123456789ab",
    "full_name": "Aarav Mehta",
    "email": "aarav.mehta@example.com",
    "role": "CUSTOMER",
    "created_at": "2026-12-11T10:16:00Z"
  }
}
```
- The raw refresh token is set only in the `HttpOnly; SameSite=Lax; Path=/api/auth` cookie and is never included in JSON responses.
- **Errors**: `401 Unauthorized` (`INVALID_CREDENTIALS`: `"Invalid email or password."` for both unknown email and wrong password), `429 Too Many Requests`.

---

### 3.3 `POST /api/auth/refresh`
- **Auth**: Public with valid unrevoked refresh token (Rate-limited)
- **Behavior**: Validates the SHA-256 hash in `refresh_token_sessions`, rejects expired or revoked tokens (`401 INVALID_REFRESH_TOKEN`), revokes all active user sessions if a revoked token is replayed, rotates the refresh cookie, and returns a new access token.
- **Credential**: Prefer the `HttpOnly` refresh cookie. A JSON refresh-token request body remains supported for non-browser clients.
- **Response `200 OK`**: `{ "access_token": "...", "token_type": "bearer", "expires_in": 900, "user": UserResponse }`; never includes the raw refresh token.

---

### 3.4 `POST /api/auth/logout`
- **Auth**: Public with refresh token
- **Request Body**: `{ "refresh_token": "..." }`
- **Response `204 No Content`**: Revokes the matching refresh token session.

---

### 3.5 `GET /api/auth/me` (`FR-02`)
- **Auth**: Bearer JWT (`CUSTOMER` or `ADMIN`)
- **Response `200 OK`**: `UserResponse`
- **Errors**: `401 Unauthorized` (`AUTHENTICATION_REQUIRED` / `TOKEN_EXPIRED` / `INVALID_TOKEN`).

---

## 4. Event Endpoints

All event endpoints require a valid Bearer JWT (`401 Unauthorized` when missing or invalid).

### 4.1 `GET /api/events` & `GET /api/events/search` (`FR-05`, `FR-06`)
- **Auth**: Bearer JWT (`CUSTOMER` or `ADMIN`). Passing `include_past=true` requires `ADMIN` (`403 Forbidden` otherwise).
- **Query Parameters**:
  - `name` (`string`, optional): Case-insensitive substring on `name`
  - `venue` (`string`, optional): Case-insensitive substring on `venue`
  - `category` (`string`, optional): Case-insensitive exact match on `category`
  - `start_date` (`datetime UTC | YYYY-MM-DD`, optional): `start_datetime >= start_date`
  - `end_date` (`datetime UTC | YYYY-MM-DD`, optional): `start_datetime <= end_date`
  - `min_price` (`Decimal >= 0`, optional): `ticket_price >= min_price`
  - `max_price` (`Decimal >= 0`, optional): `ticket_price <= max_price`
  - `include_past` (`bool`, default `false`): Admin only
  - `sort_by` (`start_datetime | ticket_price | created_at | name`, default `start_datetime`)
  - `sort_order` (`asc | desc`, default `asc`; stable tie-break by `id ASC`)
  - `page` (`int >= 1`, default `1`), `page_size` (`1..100`, default `12`)
- **Response `200 OK`**:
```json
{
  "items": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "event_code": "TECH-CONF-2026",
      "name": "Cloud Architecture Summit",
      "description": "Full-day conference on distributed systems and clean architecture.",
      "venue": "Bengaluru International Convention Centre",
      "category": "Technology",
      "start_datetime": "2026-12-20T09:00:00Z",
      "end_datetime": "2026-12-20T17:00:00Z",
      "ticket_price": "149.50",
      "total_seats": 250,
      "available_seats": 184,
      "image_url": "https://cdn.example.com/tech-2026.png",
      "created_at": "2026-12-11T08:00:00Z",
      "updated_at": "2026-12-11T08:00:00Z"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 12,
  "total_pages": 1
}
```
- **Errors**: `401`, `403` (`ADMIN_REQUIRED`), `422` (`VALIDATION_ERROR`).

---

### 4.2 `GET /api/events/{id}` (`FR-05`)
- **Auth**: Bearer JWT (`CUSTOMER` or `ADMIN`)
- **Response `200 OK`**: Single `EventResponse` object.
- **Errors**: `401`, `404` (`EVENT_NOT_FOUND`).

---

### 4.3 `POST /api/events` (`FR-03`, `FR-04`, `FR-16`)
- **Auth**: Bearer JWT (`ADMIN` only)
- **Request Body**:
```json
{
  "event_code": "tech-conf-2026",
  "name": "Cloud Architecture Summit",
  "description": "Full-day conference on distributed systems and clean architecture.",
  "venue": "Bengaluru International Convention Centre",
  "category": "Technology",
  "start_datetime": "2026-12-20T09:00:00Z",
  "end_datetime": "2026-12-20T17:00:00Z",
  "ticket_price": "149.50",
  "total_seats": 250,
  "image_url": "https://cdn.example.com/tech-2026.png"
}
```
- **Response `201 Created`**: Returns created `EventResponse` (`available_seats == total_seats`).
- **Errors**: `400` (`INVALID_EVENT_DATES` when `start_datetime <= now_utc`), `401`, `403` (`ADMIN_REQUIRED`), `409` (`EVENT_CODE_ALREADY_EXISTS`), `422` (`VALIDATION_ERROR`).

---

### 4.4 `PUT /api/events/{id}` (`FR-03`, `FR-07`, `FR-16`)
- **Auth**: Bearer JWT (`ADMIN` only)
- **Behavior**: Partial-safe update (`exclude_unset=True`); omitted fields are never overwritten.
- **Request Body**:
```json
{
  "venue": "Pune Grand Auditorium",
  "ticket_price": "175.00",
  "total_seats": 300
}
```
- **Response `200 OK`**: Updated `EventResponse`.
- **Errors**: `400` (`INVALID_EVENT_DATES`), `401`, `403`, `404` (`EVENT_NOT_FOUND`), `409` (`EVENT_CODE_ALREADY_EXISTS`, `INVALID_SEAT_REDUCTION`), `422`.

---

### 4.5 `POST /api/events/{id}/add-seats` (`FR-03`, `FR-10`)
- **Auth**: Bearer JWT (`ADMIN` only)
- **Request Body**:
```json
{
  "additional_seats": 50
}
```
- **Response `200 OK`**: Updated `EventResponse` with both `total_seats` and `available_seats` increased by `50`.
- **Errors**: `401`, `403`, `404` (`EVENT_NOT_FOUND`), `422` (`VALIDATION_ERROR`).

---

### 4.6 `DELETE /api/events/{id}` (`FR-03`, `FR-07`)
- **Auth**: Bearer JWT (`ADMIN` only)
- **Behavior**: Deletes the event if it has zero bookings. If any booking record exists (`CONFIRMED` or `CANCELLED`), rejects with `409 Conflict` (`EVENT_HAS_BOOKINGS`) to preserve booking history.
- **Response `204 No Content`**: Empty body.
- **Errors**: `401`, `403`, `404` (`EVENT_NOT_FOUND`), `409` (`EVENT_HAS_BOOKINGS`).

---

## 5. Booking Endpoints

### Assigned seat map

Authenticated `GET /api/events/{id}/seats` returns `total_seats`, `ticket_price`, `blocked_through` and `occupied`. The unavailable seats are numbers 1 through blocked_through inclusive plus the individual numbers in occupied. The endpoint never includes a customer ID. Seat numbers are stable across capacity increases. A request with a stale or out-of-bounds seat receives a 409 conflict and should reload the map.

### 5.1 `POST /api/events/{id}/book` (`FR-08`, `FR-09`, `FR-17`, `FR-18`, `FR-19`)
- **Auth**: Bearer JWT (`CUSTOMER` or `ADMIN`)
- **Optional Header**: `Idempotency-Key` (8–128 chars; scoped to `(user_id, event_id, idempotency_key)`). Replays with matching quantities and seat sets return `200 OK` + `X-Idempotent-Replay: true`; replays with different quantities or seat sets return `409 IDEMPOTENCY_KEY_CONFLICT`.
- **Request Body**:
```json
{
  "tickets": 2,
  "seat_numbers": [31, 32]
}
```
- **Validation**: `tickets` must be a strict JSON integer from 1 to 100 and must match the length of `seat_numbers`, a list of unique positive integers (rejects booleans, floats, strings, `0`, and negative numbers with `422`).
- **Response `201 Created`** (or `200 OK` on idempotent replay):
```json
{
  "id": "b7c9d1e2-1111-4222-8333-444455556666",
  "booking_reference": "EVT-4A9C1F2B8D",
  "user_id": "8a4f2c10-1234-4abc-9def-0123456789ab",
  "event_id": "550e8400-e29b-41d4-a716-446655440000",
  "ticket_quantity": 2,
  "seat_numbers": [31, 32],
  "unit_price_snapshot": "149.50",
  "total_price": "299.00",
  "status": "CONFIRMED",
  "booked_at": "2026-12-11T11:00:00Z",
  "cancelled_at": null,
  "event": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "event_code": "TECH-CONF-2026",
    "name": "Cloud Architecture Summit",
    "venue": "Bengaluru International Convention Centre",
    "category": "Technology",
    "start_datetime": "2026-12-20T09:00:00Z",
    "end_datetime": "2026-12-20T17:00:00Z"
  }
}
```
- **Errors**: `401`, `404` (`EVENT_NOT_FOUND`), `409` (`CANNOT_BOOK_PAST_EVENT`, `INSUFFICIENT_SEATS`, `IDEMPOTENCY_KEY_CONFLICT`), `422` (`VALIDATION_ERROR`).

---

### 5.2 `GET /api/bookings/me` (`FR-11`)
- **Auth**: Bearer JWT (`CUSTOMER` or `ADMIN`)
- **Query Parameters**: `status` (`CONFIRMED | CANCELLED`, optional), `page` (`1`), `page_size` (`12`)
- **Query filters**: optional `period=upcoming|past|cancelled` scopes confirmed bookings by the event start time (UTC) or cancelled bookings by status before pagination. Existing `status`, `page`, and `page_size` filters remain supported.
- **Response `200 OK`**: Paginated list of `BookingResponse` objects belonging solely to `current_user.id`, sorted by `booked_at DESC`.
- **Errors**: `401 Unauthorized`.

---

### 5.3 `POST /api/bookings/{id}/cancel` (`FR-12`, `FR-13`, `FR-14`, `FR-15`)
- **Auth**: Bearer JWT (`CUSTOMER` or `ADMIN`)
- **Response `200 OK`**:
```json
{
  "id": "b7c9d1e2-1111-4222-8333-444455556666",
  "booking_reference": "EVT-4A9C1F2B8D",
  "user_id": "8a4f2c10-1234-4abc-9def-0123456789ab",
  "event_id": "550e8400-e29b-41d4-a716-446655440000",
  "ticket_quantity": 2,
  "seat_numbers": [31, 32],
  "unit_price_snapshot": "149.50",
  "total_price": "299.00",
  "status": "CANCELLED",
  "booked_at": "2026-12-11T11:00:00Z",
  "cancelled_at": "2026-12-11T12:30:00Z",
  "event": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "event_code": "TECH-CONF-2026",
    "name": "Cloud Architecture Summit",
    "venue": "Bengaluru International Convention Centre",
    "category": "Technology",
    "start_datetime": "2026-12-20T09:00:00Z",
    "end_datetime": "2026-12-20T17:00:00Z"
  }
}
```
- **Errors**:
  - `401 Unauthorized`
  - `403 Forbidden` (`BOOKING_OWNERSHIP_REQUIRED`)
  - `404 Not Found` (`BOOKING_NOT_FOUND`)
  - `409 Conflict` (`BOOKING_ALREADY_CANCELLED`, `EVENT_ALREADY_STARTED`)

---

## 6. Admin Operations & Telemetry Endpoints

### 6.1 `GET /api/admin/analytics`
- **Auth**: Bearer JWT (`ADMIN` required)
- **Query Parameters**:
  - `start_date`: optional ISO 8601 date/datetime (normalized to `00:00:00Z`)
  - `end_date`: optional ISO 8601 date/datetime (normalized to `23:59:59Z`)
- **Response `200 OK`**:
```json
{
  "total_events": 8,
  "upcoming_events": 6,
  "confirmed_bookings": 42,
  "cancelled_bookings": 3,
  "tickets_booked": 95,
  "total_seats": 800,
  "available_seats": 705,
  "confirmed_revenue": "4250.00",
  "booking_trends": [
    {
      "date": "2026-12-11",
      "confirmed_bookings": 18,
      "cancelled_bookings": 0,
      "tickets_booked": 39,
      "revenue": "1950.00"
    }
  ],
  "top_events": [
    {
      "event_id": "550e8400-e29b-41d4-a716-446655440000",
      "event_code": "TECH-CONF-2026",
      "name": "Cloud Architecture Summit",
      "category": "Technology",
      "confirmed_tickets": 40,
      "total_seats": 120,
      "available_seats": 80,
      "revenue": "3000.00"
    }
  ]
}
```
- **Errors**: `401 Unauthorized`, `403 Forbidden` (`ADMIN_REQUIRED`), `422 Unprocessable Entity` (invalid date range).

---

### 6.2 `GET /api/admin/bookings`
- **Auth**: Bearer JWT (`ADMIN` required)
- **Query Parameters**: `status` (`CONFIRMED | CANCELLED`, optional), `event_id` (UUID, optional), `search` (booking reference, customer name/email, or event name/code), `page` (`1`), `page_size` (`20`, max `100`)
- **Response `200 OK`**: Paginated list of `AdminBookingResponse` rows containing `booking_reference`, `ticket_quantity`, `unit_price_snapshot`, `total_price`, `status`, `booked_at`, `cancelled_at`, nested `customer` (`id`, `full_name`, `email`), and nested `event` summary.
- **Errors**: `401 Unauthorized`, `403 Forbidden` (`ADMIN_REQUIRED`), `422 Unprocessable Entity`.

---

### 6.3 `GET /api/admin/activity`
- **Auth**: Bearer JWT (`ADMIN` required)
- **Query Parameters**: `action` (optional), `entity_type` (optional), `page` (`1`), `page_size` (`25`, max `100`)
- **Response `200 OK`**: Paginated list of `AuditLogResponse` entries containing `id`, `actor_user_id`, `actor_email`, `actor_full_name`, `action`, `entity_type`, `entity_id`, `metadata`, and `created_at` ordered newest first.
- **Errors**: `401 Unauthorized`, `403 Forbidden` (`ADMIN_REQUIRED`), `422 Unprocessable Entity`.
