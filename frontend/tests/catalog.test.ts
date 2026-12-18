import { expect, it, vi } from "vitest";
it("keeps the demo program available next season and separates old reservations", async () => {
  vi.useFakeTimers();
  try {
    vi.setSystemTime(new Date("2028-04-12T00:00:00Z"));
    const { CURATED_EVENTS, saveLocalBooking, getAdjustedAvailableSeats } =
      await import("../src/lib/catalog");
    const event = CURATED_EVENTS[0];
    expect(Date.parse(event.start_datetime)).toBeGreaterThan(Date.now());
    saveLocalBooking({
      id: "local-old",
      user_id: "guest",
      event_id: event.id,
      booking_reference: "OLD",
      ticket_quantity: 3,
      unit_price_snapshot: "65.00",
      total_price: "195.00",
      status: "CONFIRMED",
      booked_at: "2026-12-01T00:00:00Z",
      cancelled_at: null,
      can_cancel: false,
      event: { ...event, start_datetime: "2026-12-20T19:30:00Z" },
    });
    expect(getAdjustedAvailableSeats(event)).toEqual(event.available_seats);
  } finally {
    vi.useRealTimers();
    localStorage.clear();
  }
});
