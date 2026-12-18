import { it, expect, afterEach } from "vitest";
import { CURATED_EVENTS, cancelLocalBooking } from "../src/lib/catalog";
import { label, reserveDemo, localMap, eclipse } from "../src/lib/seats";
import { cover } from "../src/lib/art";
afterEach(() => localStorage.clear());
it("does not reuse numbers across section boundaries", () => {
  expect([1, 10, 11, 80, 81, 160, 161].map((n) => label(n, "test"))).toEqual([
    "A1",
    "A10",
    "B1",
    "H10",
    "2–A1",
    "2–H10",
    "3–A1",
  ]);
  expect(label(415, eclipse)).toEqual("Floor A · B5");
});
it("keeps all built-in posters unique and generates stable fallback art", () => {
  expect(new Set(CURATED_EVENTS.map((e) => e.image_url)).size).toEqual(
    CURATED_EVENTS.length,
  );
  const show = { event_code: "ABC", name: "Jazz night" };
  expect(cover(show)).toEqual(cover({ ...show }));
  expect(cover(show)).not.toEqual(cover({ ...show, event_code: "DEF" }));
});
it("prevents stale demo checkouts and restores the exact selection", async () => {
  const event = CURATED_EVENTS.find(
    (item) => item.event_code === "TECH-CONF-2027",
  )!;
  const ticket = await reserveDemo(event, [34, 35], "guest");
  expect(ticket.total_price).toEqual("299.00");
  await expect(reserveDemo(event, [35, 36], "guest")).rejects.toThrow(/taken/);
  expect(localMap(event).occupied).toEqual([34, 35]);
  cancelLocalBooking(ticket.id);
  expect(localMap(event).occupied).toEqual([]);
  expect(localMap(event).blocked_through).toEqual(30);
});
