import type { BookingItem, EventItem } from "./api";

const templates: EventItem[] = [
  {
    id: "curated-evt-101",
    event_code: "EVT-101",
    name: "Nocturne Chamber Ensemble",
    description:
      "An intimate candlelit evening featuring contemporary string arrangements and solo piano works inside the acoustic sanctuary of Symphony Hall.",
    venue: "Symphony Hall, Bengaluru",
    category: "Concert",
    start_datetime: "2026-12-20T19:30:00Z",
    end_datetime: "2026-12-20T22:00:00Z",
    ticket_price: "65.00",
    total_seats: 180,
    available_seats: 38,
    image_url: "/event-poster-music.webp",
    is_sold_out: false,
    has_started: false,
  },
  {
    id: "curated-evt-204",
    event_code: "TECH-CONF-2027",
    name: "Cloud Architecture Summit",
    description:
      "A full day technical summit covering distributed databases, low latency event processing, and resilient cloud infrastructure with hands on sessions.",
    venue: "Bengaluru International Convention Centre",
    category: "Technology",
    start_datetime: "2027-01-01T09:00:00Z",
    end_datetime: "2027-01-01T18:00:00Z",
    ticket_price: "149.50",
    total_seats: 80,
    available_seats: 50,
    image_url: "/event-poster-summit.webp",
    is_sold_out: false,
    has_started: false,
  },
  {
    id: "curated-evt-309",
    event_code: "EVT-309",
    name: "Analog Film & Sound Retrospective",
    description:
      "Curated 35mm screenings paired with live modular synth accompaniment and a director Q&A under the open courtyard sky.",
    venue: "Heritage Courtyard, Delhi",
    category: "Workshop",
    start_datetime: "2026-12-28T18:00:00Z",
    end_datetime: "2026-12-28T21:30:00Z",
    ticket_price: "45.00",
    total_seats: 90,
    available_seats: 16,
    image_url: "/event-poster-film.webp",
    is_sold_out: false,
    has_started: false,
  },
  {
    id: "curated-evt-412",
    event_code: "EVT-412",
    name: "Midnight Jazz Quartet",
    description:
      "Late night acoustic jazz featuring original compositions and timeless standards in an intimate rooftop lounge.",
    venue: "Skyline Terrace, Hyderabad",
    category: "Concert",
    start_datetime: "2027-01-04T20:00:00Z",
    end_datetime: "2027-01-04T23:00:00Z",
    ticket_price: "55.00",
    total_seats: 120,
    available_seats: 29,
    image_url: "/event-poster-jazz.webp",
    is_sold_out: false,
    has_started: false,
  },
  {
    id: "curated-evt-518",
    event_code: "EVT-518",
    name: "Design Engineering Meetup",
    description:
      "Practical talks on motion choreography, accessible typography, and high craft product interfaces by local engineering leads.",
    venue: "Foundry Studio, Pune",
    category: "Meetup",
    start_datetime: "2027-01-09T17:30:00Z",
    end_datetime: "2027-01-09T20:30:00Z",
    ticket_price: "25.00",
    total_seats: 100,
    available_seats: 54,
    image_url: "/admin-bg.webp",
    is_sold_out: false,
    has_started: false,
  },
  {
    id: "curated-evt-625",
    event_code: "EVT-625",
    name: "AI Systems & Evaluation Workshop",
    description:
      "Build reliable evaluation pipelines, structured outputs, and production monitoring for LLM powered applications.",
    venue: "Tech Pavilion, Chennai",
    category: "Workshop",
    start_datetime: "2027-01-15T10:00:00Z",
    end_datetime: "2027-01-15T16:30:00Z",
    ticket_price: "85.00",
    total_seats: 80,
    available_seats: 19,
    image_url: "/event-poster-ai.webp",
    is_sold_out: false,
    has_started: false,
  },
  {
    id: "curated-founders",
    event_code: "LAST-SEAT-2027",
    name: "Final Seat Founders Roundtable",
    venue: "Bengaluru Indiranagar Studio",
    category: "Community",
    description:
      "Ten founders around one table. Bring a challenge from your business for a working session on hiring, fundraising and finding your first customers.",
    start_datetime: "2027-01-12T10:55:00Z",
    end_datetime: "2027-01-12T13:30:00Z",
    total_seats: 10,
    available_seats: 1,
    ticket_price: "250.00",
    image_url: "/event-poster-design.webp",
    is_sold_out: false,
    has_started: false,
  },
  {
    id: "curated-eclipse",
    event_code: "ECLIPSE-2027",
    name: "Eclipse World Tour",
    category: "Concert",
    venue: "DY Patil Stadium, Mumbai",
    description:
      "A stadium show in seven sections. Explore the arena, choose a section and preview the sightline from your seat.",
    start_datetime: "2027-11-20T13:30:00Z",
    end_datetime: "2027-11-20T16:00:00Z",
    total_seats: 560,
    available_seats: 469,
    ticket_price: "2499.00",
    image_url: "/eclipse.webp",
    is_sold_out: false,
    has_started: false,
  },
];

// The offline examples repeat each year. Preserve historical tickets at
// their original times and never carry their inventory into the next show.
export const CURATED_EVENTS = templates.map((event) => {
  const start = new Date(event.start_datetime),
    end = new Date(event.end_datetime);
  while (start.getTime() <= Date.now()) {
    start.setUTCFullYear(start.getUTCFullYear() + 1);
    end.setUTCFullYear(end.getUTCFullYear() + 1);
  }
  return {
    ...event,
    start_datetime: start.toISOString(),
    end_datetime: end.toISOString(),
  };
});

const LOCAL_BOOKINGS_KEY = "eventra_local_bookings_v1";

export function getCuratedEventById(eventId: string): EventItem | undefined {
  return CURATED_EVENTS.find((e) => e.id === eventId);
}

export function loadLocalBookings(): BookingItem[] {
  try {
    const raw = localStorage.getItem(LOCAL_BOOKINGS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as BookingItem[]) : [];
  } catch {
    return [];
  }
}

export function saveLocalBooking(booking: BookingItem): void {
  const existing = loadLocalBookings();
  localStorage.setItem(
    LOCAL_BOOKINGS_KEY,
    JSON.stringify([booking, ...existing]),
  );
}

export function cancelLocalBooking(bookingId: string): BookingItem | null {
  const existing = loadLocalBookings();
  let updatedItem: BookingItem | null = null;
  const next = existing.map((item) => {
    if (item.id === bookingId) {
      if (Date.parse(item.event.start_datetime) <= Date.now())
        throw new Error("This event has already started.");
      updatedItem = {
        ...item,
        status: "CANCELLED",
        cancelled_at: new Date().toISOString(),
        can_cancel: false,
      };
      return updatedItem;
    }
    return item;
  });
  localStorage.setItem(LOCAL_BOOKINGS_KEY, JSON.stringify(next));
  return updatedItem;
}

export function getAdjustedAvailableSeats(event: EventItem): number {
  if (!event.id.startsWith("curated-")) return event.available_seats;
  const booked = loadLocalBookings()
    .filter(
      (b) =>
        b.event_id === event.id &&
        Date.parse(b.event.start_datetime) ===
          Date.parse(event.start_datetime) &&
        b.status === "CONFIRMED",
    )
    .reduce((sum, b) => sum + b.ticket_quantity, 0);
  return Math.max(0, event.available_seats - booked);
}
