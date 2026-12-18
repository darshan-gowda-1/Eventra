import type { EventItem, BookingItem } from "./api";
import { sections, tiers, takenSeats } from "../features/stadium/concert";
import { loadLocalBookings, saveLocalBooking } from "./catalog";

export type Inventory = {
  total_seats: number;
  blocked_through: number;
  occupied: number[];
  ticket_price: string;
};
export const block = 80;
export const eclipse = "curated-eclipse";
export const sectionOf = (n: number) => Math.floor((n - 1) / block);
export const rowOf = (n: number) =>
  String.fromCharCode(65 + Math.floor(((n - 1) % block) / 10));
export const numberOf = (n: number) => ((n - 1) % 10) + 1;
export function label(n: number, id: string) {
  const section = sectionOf(n);
  return (
    (id === eclipse
      ? sections[section].name + " · "
      : section
        ? section + 1 + "–"
        : "") +
    rowOf(n) +
    numberOf(n)
  );
}
export function unitPrice(event: EventItem, section: number) {
  if (event.id !== eclipse) return event.ticket_price;
  return tiers[sections[section].tier].amount.toFixed(2);
}
export const money = (id: string, price: string) =>
  id === eclipse ? "₹" + Number(price).toLocaleString("en-IN") : "$" + price;
export function localMap(event: EventItem): Inventory {
  const tour = event.id === eclipse;
  const occupied = tour
    ? sections.flatMap((_, index) =>
        Array.from(takenSeats, (n) => n + 1 + index * block),
      )
    : [];
  let prefix = tour ? 0 : event.total_seats - event.available_seats;
  for (const ticket of loadLocalBookings()) {
    if (
      ticket.status !== "CONFIRMED" ||
      ticket.event_id !== event.id ||
      Date.parse(ticket.event.start_datetime) !==
        Date.parse(event.start_datetime)
    )
      continue;
    if (ticket.seat_numbers?.length) occupied.push(...ticket.seat_numbers);
    else prefix += ticket.ticket_quantity;
  }
  return {
    total_seats: event.total_seats,
    blocked_through: prefix,
    occupied,
    ticket_price: event.ticket_price,
  };
}
export async function locked<T>(callback: () => T) {
  return navigator.locks
    ? navigator.locks.request("eventra-demo-inventory", callback)
    : callback();
}
export function reserveDemo(
  event: EventItem,
  seat_numbers: number[],
  user_id: string,
) {
  return locked(() => {
    const { blocked_through, occupied, total_seats } = localMap(event);
    if (
      !seat_numbers.length ||
      seat_numbers.length !== new Set(seat_numbers).size ||
      seat_numbers.some(
        (n) => n <= blocked_through || n > total_seats || occupied.includes(n),
      )
    )
      throw new Error("A seat was just taken. Please check the map.");
    if (Date.parse(event.start_datetime) <= Date.now())
      throw new Error("This event has started.");
    const unit = unitPrice(event, sectionOf(seat_numbers[0]));
    const id = crypto.randomUUID();
    const { name, venue, category, event_code, start_datetime, end_datetime } =
      event;
    const ticket: BookingItem = {
      id: "local-" + id,
      booking_reference: "EVT-" + id.slice(0, 8).toUpperCase(),
      user_id,
      event_id: event.id,
      seat_numbers,
      ticket_quantity: seat_numbers.length,
      unit_price_snapshot: unit,
      total_price: (
        (Math.round(Number(unit) * 100) * seat_numbers.length) /
        100
      ).toFixed(2),
      status: "CONFIRMED",
      booked_at: new Date().toISOString(),
      cancelled_at: null,
      can_cancel: true,
      event: {
        id: event.id,
        name,
        venue,
        category,
        event_code,
        start_datetime,
        end_datetime,
      },
    };
    saveLocalBooking(ticket);
    return ticket;
  });
}
