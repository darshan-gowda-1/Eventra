# EVENTRA — Database Design

> **Engine**: PostgreSQL 16  
> **ORM & Migrations**: SQLAlchemy 2.0 (Typed `Mapped` models) + Alembic  
> **Precision Standards**: `NUMERIC(10, 2)` for currency; `TIMESTAMPTZ` (UTC) for all timestamps; `UUID` primary keys; explicit constraint naming conventions.

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    USERS {
        uuid id PK
        varchar full_name
        varchar email UK "Normalized lowercase, unique"
        varchar password_hash "Argon2id hash"
        user_role role "CUSTOMER | ADMIN"
        timestamptz created_at "UTC"
        timestamptz updated_at "UTC"
    }

    EVENTS {
        uuid id PK
        varchar event_code UK "Normalized uppercase, unique"
        varchar name
        text description
        varchar venue
        varchar category
        timestamptz start_datetime "UTC"
        timestamptz end_datetime "UTC (> start_datetime)"
        numeric ticket_price "NUMERIC(10,2), CHECK >= 0"
        integer total_seats "CHECK >= 1"
        integer available_seats "CHECK >= 0 AND <= total_seats"
        varchar image_url "Nullable"
        timestamptz created_at "UTC"
        timestamptz updated_at "UTC"
    }

    BOOKINGS {
        uuid id PK
        varchar booking_reference UK "Unique uppercase reference"
        uuid user_id FK "References users.id (RESTRICT)"
        uuid event_id FK "References events.id (RESTRICT)"
        integer ticket_quantity "CHECK >= 1"
        numeric unit_price "NUMERIC(10,2) snapshot at booking"
        numeric total_price "NUMERIC(10,2) = ROUND(unit_price * ticket_quantity, 2)"
        booking_status status "CONFIRMED | CANCELLED"
        timestamptz booked_at "UTC"
        timestamptz cancelled_at "Nullable UTC"
    }

    AUDIT_LOGS {
        uuid id PK
        uuid actor_user_id FK "Nullable, references users.id (SET NULL)"
        varchar action
        varchar entity_type
        uuid entity_id "Nullable"
        jsonb metadata
        timestamptz created_at "UTC"
    }

    REFRESH_TOKEN_SESSIONS {
        uuid id PK
        uuid user_id FK "References users.id (CASCADE)"
        varchar token_hash UK
        timestamptz expires_at "UTC"
        timestamptz revoked_at "Nullable UTC"
        timestamptz created_at "UTC"
    }

    USERS ||--o{ BOOKINGS : "places"
    EVENTS ||--o{ BOOKINGS : "receives"
    USERS ||--o{ AUDIT_LOGS : "triggers"
    USERS ||--o{ REFRESH_TOKEN_SESSIONS : "owns"
```

---

## 2. Explicit Constraint Naming Convention

```python
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
```

---

## 3. Complete PostgreSQL Schema (DDL)

```sql
CREATE TYPE user_role AS ENUM ('CUSTOMER', 'ADMIN');
CREATE TYPE booking_status AS ENUM ('CONFIRMED', 'CANCELLED');

CREATE TABLE users (
    id UUID NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role user_role NOT NULL DEFAULT 'CUSTOMER',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_users PRIMARY KEY (id),
    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT ck_users_email_normalized CHECK (email = LOWER(TRIM(email)) AND LENGTH(TRIM(email)) > 0),
    CONSTRAINT ck_users_full_name_nonempty CHECK (LENGTH(TRIM(full_name)) > 0)
);

CREATE TABLE events (
    id UUID NOT NULL,
    event_code VARCHAR(50) NOT NULL,
    name VARCHAR(200) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    venue VARCHAR(200) NOT NULL,
    category VARCHAR(100) NOT NULL,
    start_datetime TIMESTAMPTZ NOT NULL,
    end_datetime TIMESTAMPTZ NOT NULL,
    ticket_price NUMERIC(10, 2) NOT NULL,
    total_seats INTEGER NOT NULL,
    available_seats INTEGER NOT NULL,
    image_url VARCHAR(500) NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_events PRIMARY KEY (id),
    CONSTRAINT uq_events_event_code UNIQUE (event_code),
    CONSTRAINT ck_events_event_code_normalized CHECK (event_code = UPPER(TRIM(event_code)) AND LENGTH(TRIM(event_code)) > 0),
    CONSTRAINT ck_events_end_after_start CHECK (end_datetime > start_datetime),
    CONSTRAINT ck_events_ticket_price_nonnegative CHECK (ticket_price >= 0),
    CONSTRAINT ck_events_total_seats_positive CHECK (total_seats >= 1),
    CONSTRAINT ck_events_available_seats_nonnegative CHECK (available_seats >= 0),
    CONSTRAINT ck_events_total_gte_available_seats CHECK (total_seats >= available_seats)
);

CREATE TABLE bookings (
    id UUID NOT NULL,
    booking_reference VARCHAR(32) NOT NULL,
    user_id UUID NOT NULL,
    event_id UUID NOT NULL,
    ticket_quantity INTEGER NOT NULL,
    unit_price NUMERIC(10, 2) NOT NULL,
    total_price NUMERIC(10, 2) NOT NULL,
    status booking_status NOT NULL DEFAULT 'CONFIRMED',
    booked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    cancelled_at TIMESTAMPTZ NULL,
    CONSTRAINT pk_bookings PRIMARY KEY (id),
    CONSTRAINT uq_bookings_booking_reference UNIQUE (booking_reference),
    CONSTRAINT fk_bookings_user_id_users FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_bookings_event_id_events FOREIGN KEY (event_id) REFERENCES events (id) ON DELETE RESTRICT,
    CONSTRAINT ck_bookings_ticket_quantity_positive CHECK (ticket_quantity >= 1),
    CONSTRAINT ck_bookings_unit_price_nonnegative CHECK (unit_price >= 0),
    CONSTRAINT ck_bookings_total_price_nonnegative CHECK (total_price >= 0),
    CONSTRAINT ck_bookings_total_price_matches_snapshot CHECK (total_price = ROUND(unit_price * ticket_quantity, 2)),
    CONSTRAINT ck_bookings_cancellation_timestamp_consistency CHECK (
        (status = 'CONFIRMED' AND cancelled_at IS NULL) OR
        (status = 'CANCELLED' AND cancelled_at IS NOT NULL)
    )
);

CREATE TABLE audit_logs (
    id UUID NOT NULL,
    actor_user_id UUID NULL,
    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(100) NOT NULL,
    entity_id UUID NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_audit_logs PRIMARY KEY (id),
    CONSTRAINT fk_audit_logs_actor_user_id_users FOREIGN KEY (actor_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE TABLE refresh_token_sessions (
    id UUID NOT NULL,
    user_id UUID NOT NULL,
    token_hash VARCHAR(255) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_refresh_token_sessions PRIMARY KEY (id),
    CONSTRAINT uq_refresh_token_sessions_token_hash UNIQUE (token_hash),
    CONSTRAINT fk_refresh_token_sessions_user_id_users FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

-- Indexes
CREATE INDEX ix_events_start_datetime ON events (start_datetime);
CREATE INDEX ix_events_category_start_datetime ON events (category, start_datetime);
CREATE INDEX ix_events_ticket_price ON events (ticket_price);
CREATE INDEX ix_events_venue ON events (venue);
CREATE INDEX ix_events_name ON events (name);
CREATE INDEX ix_bookings_user_id_booked_at ON bookings (user_id, booked_at);
CREATE INDEX ix_bookings_event_id ON bookings (event_id);
CREATE INDEX ix_bookings_status ON bookings (status);
CREATE INDEX ix_audit_logs_actor_user_id ON audit_logs (actor_user_id);
CREATE INDEX ix_audit_logs_entity_type_entity_id ON audit_logs (entity_type, entity_id);
CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);
CREATE INDEX ix_refresh_token_sessions_user_id ON refresh_token_sessions (user_id);
CREATE INDEX ix_refresh_token_sessions_expires_at ON refresh_token_sessions (expires_at);
```

---

## 4. Key Design Decisions

1. **Historical Booking Preservation (`ON DELETE RESTRICT`)**: `bookings.user_id` and `bookings.event_id` both use `ON DELETE RESTRICT` so events or users with booking records cannot be hard-deleted, preserving financial and audit integrity.
2. **Exact Monetary Snapshots (`NUMERIC(10, 2)`)**: `bookings.unit_price` and `bookings.total_price` capture price at booking time and are cross-checked with `ck_bookings_total_price_matches_snapshot`.
3. **Database-Backstopped State Machine**: `ck_bookings_cancellation_timestamp_consistency` guarantees `CONFIRMED` bookings never carry a `cancelled_at` timestamp and `CANCELLED` bookings always record when they were cancelled.
4. **JSONB Audit Metadata**: `audit_logs.metadata` uses PostgreSQL `JSONB` for structured, indexable event metadata without schema churn.
