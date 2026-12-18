# EVENTRA — Business Rules & Concurrency Control

---

## 1. Core Domain Invariants

Every operation in EVENTRA must preserve these global invariants:

1. **Seat Conservation Invariant**:  
   For every event, at any committed state:
   `0 <= available_seats <= total_seats` AND `available_seats == total_seats - blocked_through - count(confirmed assigned seat numbers)`.
2. **Monetary Precision Invariant**:  
   All prices and totals use Python `Decimal` quantized to `0.01` with `ROUND_HALF_UP`, backed by PostgreSQL `NUMERIC(10, 2)`. Floating-point types (`float`) are strictly forbidden in monetary calculations.
3. **UTC Temporal Invariant**:  
   All comparisons (`starts_at > now_utc`) compare timezone-aware `datetime(..., tzinfo=timezone.utc)` objects obtained via an injectable UTC clock provider (`now_utc()`).
4. **Booking Price Snapshot Invariant (`FR-19`)**:  
   `booking.unit_price` equals `event.ticket_price` at the exact instant of booking confirmation and is immutable afterward.

---

## 2. Booking Algorithm (`FR-08`, `FR-09`, `FR-17`, `FR-18`, `FR-19`)

The booking endpoint accepts a quantity and exactly that many unique positive seat numbers. The maximum is 100 per booking. A selection is tentative until the transaction succeeds.

1. Lock the event using SELECT FOR UPDATE and check the idempotency key for the current user and event. Match the sorted set of chairs on replay.
2. Reject started events or insufficient capacity. Gather numbers from confirmed bookings. Reserve the first K positions for historical or seeded inventory without assigned numbers, where K equals total capacity minus available capacity minus confirmed assigned seats.
3. Reject the entire request if any number is outside capacity, in the blocked prefix or already assigned. Otherwise deduct the quantity, snapshot prices and insert the booking with the sorted numbers and the audit entry atomically.
4. A cancellation changes the booking status and restores capacity. Old assignments remain visible on the cancelled ticket. Only confirmed bookings contribute occupied numbers. A capacity decrease must preserve the highest active number.

See the executable implementation in app/services/booking_service.py and the request and response format in API_SPECIFICATION.md.

## 3. Cancellation Algorithm (`FR-12`, `FR-13`, `FR-14`, `FR-15`)

```mermaid
flowchart TD
    Start["POST /api/v1/bookings/{booking_id}/cancel (actor_id)"] --> BeginTx["BEGIN TRANSACTION (SET LOCAL lock_timeout = 3s)"]
    BeginTx --> Peek["Fetch booking.event_id (lightweight read) -> exists?"]
    Peek -- No --> Rollback404["ROLLBACK -> 404 BOOKING_NOT_FOUND"]
    Peek -- Yes --> LockEvent["LOCK 1: SELECT * FROM events WHERE id = :event_id FOR UPDATE"]
    LockEvent --> LockBooking["LOCK 2: SELECT * FROM bookings WHERE id = :booking_id FOR UPDATE"]
    LockBooking --> OwnerCheck{"booking.user_id == actor_id?"}
    OwnerCheck -- No --> Rollback403["ROLLBACK -> 403 BOOKING_OWNERSHIP_REQUIRED"]
    OwnerCheck -- Yes --> StatusCheck{"booking.status == CONFIRMED?"}
    StatusCheck -- No --> RollbackDup["ROLLBACK -> 409 BOOKING_ALREADY_CANCELLED"]
    StatusCheck -- Yes --> TimeCheck{"event.starts_at > now_utc?"}
    TimeCheck -- No --> RollbackStarted["ROLLBACK -> 409 EVENT_ALREADY_STARTED"]
    TimeCheck -- Yes --> Restore["booking.status = CANCELLED; booking.cancelled_at = now_utc; event.available_seats += booking.quantity"]
    Restore --> Commit["COMMIT TRANSACTION"]
    Commit --> Ok200["200 OK (BookingResponse)"]
```

### Why Lock `events` Before `bookings`?
If `cancel_booking` locked `bookings` first and `events` second while `add_seats` or `create_booking` locked `events` first, concurrent operations could interleave into lock contention or deadlocks if an operation touched both tables. By enforcing a **canonical global lock order (`events` -> `bookings`)**, circular waits are eliminated across the entire codebase.

---

## 4. Event Management Rules (`FR-04`, `FR-07`, `FR-10`, `FR-16`)

1. **Unique Event Code (`FR-16`)**:
   - Normalize `event_code = raw_code.strip().upper()`.
   - Pre-check `event_repo.exists_by_code(event_code)` AND catch SQLAlchemy `IntegrityError` on `uq_events_event_code` (handling simultaneous concurrent creates cleanly) -> `409 Conflict` (`EVENT_CODE_ALREADY_EXISTS`).
2. **Event Creation (`FR-04`)**:
   - Require `ADMIN` role.
   - Require `starts_at > now_utc`.
   - Require `total_seats > 0`, `ticket_price >= Decimal("0.00")`.
   - Set `available_seats = total_seats`.
3. **Add Seats (`FR-10`)**:
   - Require `ADMIN` role.
   - Require `additional_seats >= 1`.
   - Acquire `SELECT ... FOR UPDATE` on `events` row.
   - Atomically increment `event.total_seats += additional_seats` and `event.available_seats += additional_seats`.
4. **Update Event (`FR-07`, `FR-19`)**:
   - Require `ADMIN` role.
   - Acquire `SELECT ... FOR UPDATE` on `events` row if `total_seats` is modified.
   - Compute `booked_seats = event.total_seats - event.available_seats`.
   - Reject `new_total_seats < booked_seats` with `409 Conflict` (`INVALID_SEAT_REDUCTION`).
   - Recalculate `event.available_seats = new_total_seats - booked_seats`.
   - Changing `ticket_price` updates only `events.ticket_price`; historical `bookings.unit_price` values remain untouched.
5. **Delete Event (`FR-07`)**:
   - Require `ADMIN` role.
   - Acquire `SELECT ... FOR UPDATE` on `events` row.
   - Check `booking_repo.exists_for_event(event_id)`. If `True`, reject with `409 Conflict` (`EVENT_HAS_BOOKINGS`).
   - Otherwise execute `DELETE` inside the transaction (`204 No Content`).

---

## 5. Concurrency-Control Strategy

### 5.1 The Overselling Race Condition
Suppose Event E has `available_seats = 2`. User A requests 2 tickets and User B simultaneously requests 2 tickets:
- **Without locking**: Both transactions read `available_seats = 2`, pass the `2 >= 2` check, and write `available_seats = 0`—confirming 4 tickets for 2 physical seats (classic **lost update / write skew**).

### 5.2 Strategy Comparison

| Approach | Mechanism | Pros | Cons | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **Pessimistic Row Locking (`SELECT ... FOR UPDATE`)** | Transaction acquires exclusive row lock on `events` row before reading `available_seats` | Zero lost updates; no client retry loops; uniform across booking, cancellation, and `add_seats` | Serializes concurrent writes *to the same event* (writes to different events run fully in parallel) | **CHOSEN (Primary)** |
| **Atomic Conditional `UPDATE`** | `UPDATE events SET available_seats = available_seats - :q WHERE id = :id AND available_seats >= :q` | Very fast single statement | Harder to distinguish `EVENT_NOT_FOUND` vs `PAST_EVENT` vs `INSUFFICIENT_SEATS` cleanly without extra queries | Secondary defense pattern |
| **Optimistic Locking (`version` column)** | Read `version`, update `WHERE version = :v`, retry on 0 rows affected | Lock-free reads | High contention on popular events causes retry storms and `409` failures even when seats exist | Rejected |

### 5.3 Multi-Layer Defense in Depth
1. **Primary Guard**: `SELECT ... FROM events WHERE id = :id FOR UPDATE` inside a PostgreSQL `READ COMMITTED` transaction.
   - Under `READ COMMITTED`, Transaction B blocks until Transaction A commits or rolls back, and then PostgreSQL re-fetches the **newly committed** `available_seats` value—preventing stale reads.
2. **Bounded Wait**: `SET LOCAL lock_timeout = '3000ms'` fails fast if a lock cannot be acquired within 3 seconds instead of exhausting connection pools.
3. **Database Backstop**: `CHECK (available_seats >= 0)` and `CHECK (available_seats <= total_seats)` guarantee physical impossibility of overselling even in the presence of application bugs.
