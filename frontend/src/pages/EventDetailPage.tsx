import { useNow } from "../lib/useNow";
import { useState, useEffect, useRef } from "react";
import { useParams, Link, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CalendarBlank,
  MapPin,
  CheckCircle,
  X,
  ArrowRight,
  Armchair,
} from "@phosphor-icons/react";
import {
  fetchEventById,
  createBooking,
  type BookingItem,
  type EventItem,
  apiFetch,
} from "../lib/api";
import { useAuth } from "../lib/session";
import { getCuratedEventById } from "../lib/catalog";
import { localDate } from "../lib/program";
import { Poster } from "../components/EventGrid";
import { PremiumTicketPass } from "../components/PremiumTicketPass";
import {
  block,
  eclipse,
  label,
  localMap,
  money,
  reserveDemo,
  sectionOf,
  unitPrice,
  type Inventory,
} from "../lib/seats";
import { SeatPicker } from "../components/SeatPicker";
import { sections } from "../features/stadium/concert";
import "./booking.css";

export function EventDetailPage() {
  const { eventId = "" } = useParams();
  const { user, isLoading } = useAuth();
  const curated = getCuratedEventById(eventId);
  const enabled = !!user && !curated;
  const event = useQuery({
    queryKey: ["event", eventId, user?.id],
    queryFn: () => fetchEventById(eventId),
    enabled,
    retry: false,
  });
  const seats = useQuery({
    queryKey: ["seats", eventId, user?.id],
    queryFn: () => apiFetch<Inventory>("/events/" + eventId + "/seats"),
    enabled,
    staleTime: 0,
    refetchInterval: 15000,
    retry: 1,
  });
  const [version, refresh] = useState(0);
  useEffect(() => {
    const sync = () => refresh((v) => v + 1);
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);
  if (isLoading || event.isLoading || seats.isLoading)
    return (
      <div className="loader" role="status">
        Loading the seating plan…
      </div>
    );
  if (!curated && !user)
    return (
      <div className="loader">
        <h1>Sign in to see this event</h1>
        <Link className="cta" to="/login" state={{ eventId }}>
          Sign in
        </Link>
      </div>
    );
  const show = curated ?? event.data;
  const map = curated ? localMap(curated) : seats.data;
  if (!show || !map)
    return (
      <div className="loader">
        <h1 className="heading-3">Seating plan unavailable</h1>
        <button
          className="cta"
          onClick={() => {
            void event.refetch();
            void seats.refetch();
          }}
        >
          Try again
        </button>
        <Link to="/events">Back to events</Link>
      </div>
    );
  return (
    <Checkout
      key={eventId + "-" + user?.id}
      event={{
        ...show,
        ticket_price: map.ticket_price,
        total_seats: map.total_seats,
      }}
      map={map}
      demo={!!curated}
      refresh={() => (curated ? refresh(version + 1) : void seats.refetch())}
    />
  );
}

function Checkout({
  event,
  map,
  demo,
  refresh,
}: {
  event: EventItem;
  map: Inventory;
  demo: boolean;
  refresh: () => void;
}) {
  const [search] = useSearchParams();
  const now = useNow();
  const { user } = useAuth();
  const cache = useQueryClient();
  const tour = event.id === eclipse;
  const taken = new Set(map.occupied);
  const unavailable = (n: number) =>
    n <= map.blocked_through || taken.has(n) || n > map.total_seats;
  const remaining = map.total_seats - map.blocked_through - taken.size;
  const blocks = Math.ceil(map.total_seats / block);
  const [current, change] = useState(() => {
    const target = Number(search.get("section"));
    if (Number.isInteger(target) && target > 0 && target <= blocks)
      return target - 1;
    let n = map.blocked_through + 1;
    while (n < map.total_seats && taken.has(n)) n++;
    return remaining > 0 ? sectionOf(n) : 0;
  });
  const section = Math.min(current, blocks - 1);
  const [selected, setSelected] = useState<number[]>([]);
  const [message, warn] = useState("");
  const [busy, setBusy] = useState(false);
  const [ticket, confirm] = useState<BookingItem>();
  const attempt = useRef({ key: "", selection: "" });
  const pending = useRef(false);
  const price = unitPrice(event, section);
  const amount = (
    (Math.round(Number(price) * 100) * selected.length) /
    100
  ).toFixed(2);
  const closed = event.has_started || Date.parse(event.start_datetime) <= now;
  const conflict = selected.some(unavailable);
  function choose(n: number) {
    if (busy || closed || unavailable(n)) return;
    warn("");
    const rest = selected.filter((i) => !unavailable(i));
    if (!rest.includes(n) && rest.length >= 100) {
      warn("Each reservation can include up to 100 seats.");
      return;
    }
    setSelected(rest.includes(n) ? rest.filter((i) => i !== n) : [...rest, n]);
  }
  async function book() {
    if (!selected.length || conflict || pending.current || closed) return;
    pending.current = true;
    setBusy(true);
    warn("");
    const ordered = [...selected].sort((a, b) => a - b);
    try {
      const signature = ordered.join(",");
      if (signature !== attempt.current.selection)
        attempt.current = { selection: signature, key: crypto.randomUUID() };
      const result = demo
        ? await reserveDemo(event, ordered, user?.id ?? "guest")
        : await createBooking(event.id, ordered, attempt.current.key);
      confirm(result);
      for (const key of ["events", "event", "bookings", "seats"])
        void cache.invalidateQueries({ queryKey: [key] });
      window.scrollTo({ top: 0, behavior: "instant" });
    } catch (error) {
      warn(
        error instanceof Error
          ? error.message
          : "Unable to reserve these seats.",
      );
      refresh();
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }
  if (ticket)
    return (
      <section className="wrap receipt">
        <CheckCircle size={48} weight="fill" />
        <h1>Your digital ticket is ready</h1>
        <PremiumTicketPass booking={ticket} />
        <div className="actions">
          <Link to="/bookings" className="cta">
            View my bookings <ArrowRight />
          </Link>
          <Link to="/events" className="ghost">
            Explore events
          </Link>
        </div>
      </section>
    );
  return (
    <div className="wrap purchase">
      <Link className="return-link" to={tour ? "/stadium" : "/events"}>
        <ArrowLeft />
        {tour ? "All sections" : "All events"}
      </Link>
      <div className="purchase-grid">
        <section className="venue-panel">
          <div className="map-head">
            <h1>Choose your seats</h1>
            <span>
              {remaining > 0
                ? remaining + " of " + map.total_seats + " open"
                : "Sold out"}
            </span>
          </div>
          {blocks > 1 && (
            <div className="section-row">
              <label>
                Section{" "}
                <select
                  aria-label="Section"
                  disabled={busy}
                  value={section}
                  onChange={(e) => {
                    change(Number(e.target.value));
                    if (tour) setSelected([]);
                    warn("");
                  }}
                >
                  {Array.from({ length: blocks }, (_, i) => (
                    <option key={i} value={i}>
                      {tour
                        ? sections[i].name +
                          " · " +
                          money(event.id, unitPrice(event, i))
                        : String(i + 1).padStart(2, "0") + " / " + blocks}
                    </option>
                  ))}
                </select>
              </label>
              {tour ? (
                <span>One section per booking</span>
              ) : (
                <span>
                  Seats {section * block + 1}–
                  {Math.min(map.total_seats, (section + 1) * block)}
                </span>
              )}
            </div>
          )}
          <SeatPicker
            key={section}
            event={event}
            section={section}
            selected={selected}
            unavailable={unavailable}
            choose={choose}
            locked={busy || closed}
          />
        </section>
        <aside className="basket">
          <div className="bill-image">
            <Poster event={event} />
            <span>{event.category}</span>
          </div>
          <div className="bill">
            <h2>{event.name}</h2>
            <p>
              <CalendarBlank />
              {localDate(event.start_datetime)} ·{" "}
              {new Date(event.start_datetime).toLocaleTimeString("en-US", {
                hour: "numeric",
                minute: "2-digit",
              })}
            </p>
            <p>
              <MapPin />
              {event.venue}
            </p>
            <div className="line">
              <strong>
                Your seats {selected.length > 0 && "(" + selected.length + ")"}
              </strong>
              <span>{money(event.id, price)} each</span>
            </div>
            <div className="chips" aria-live="polite">
              {!selected.length && (
                <span>
                  <Armchair />
                  Select a chair on the map
                </span>
              )}
              {selected.map((n) => (
                <button
                  key={n}
                  className={unavailable(n) ? "lost" : ""}
                  disabled={busy}
                  aria-label={"Remove " + label(n, event.id)}
                  onClick={() => setSelected(selected.filter((v) => v !== n))}
                >
                  {label(n, event.id)}
                  <X />
                </button>
              ))}
            </div>
            <div className="line">
              <strong>Total</strong>
              <b>{money(event.id, amount)}</b>
            </div>
            {(conflict || message || closed) && (
              <div role="alert">
                {closed
                  ? "This event has started."
                  : conflict
                    ? "A selected seat is no longer available. Remove it or choose a new chair."
                    : message}
              </div>
            )}
            <button
              className="cta book"
              disabled={!selected.length || busy || closed || conflict}
              onClick={book}
            >
              {busy ? "Reserving…" : "Confirm booking"}
              <ArrowRight weight="bold" />
            </button>
            <small>
              {demo
                ? "This demo ticket is saved in your browser."
                : "Seats are reserved on confirmation."}{" "}
              No payment is collected.
            </small>
          </div>
        </aside>
      </div>
      {event.description && (
        <section className="about-show">
          <h2>About the event</h2>
          <p>{event.description}</p>
        </section>
      )}
    </div>
  );
}
