import { money, eclipse } from "../lib/seats";
import { cover } from "../lib/art";
import { Link } from "react-router-dom";
import { Heart, MapPin, ArrowUpRight, Ticket } from "@phosphor-icons/react";
import { getAdjustedAvailableSeats } from "../lib/catalog";
import type { EventItem } from "../lib/api";
import { localDate, useSaved } from "../lib/program";
export function Poster({ event }: { event: EventItem }) {
  return (
    <img
      loading="lazy"
      alt=""
      src={event.image_url || cover(event)}
      onError={(e) => {
        const fallback = cover(event);
        if (e.currentTarget.src !== new URL(fallback, location.href).href)
          e.currentTarget.src = fallback;
      }}
    />
  );
}
export function EventGrid({
  events,
  loading = false,
  savedOnly = false,
}: {
  events: EventItem[];
  loading?: boolean;
  savedOnly?: boolean;
}) {
  const { ids, toggle, failed } = useSaved();
  if (loading)
    return (
      <div className="event-grid" aria-busy="true">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="skeleton animate-pulse" />
        ))}
      </div>
    );
  const list = savedOnly ? events.filter((e) => ids.includes(e.id)) : events;
  if (!list.length)
    return (
      <div className="empty">
        <Ticket size={32} />
        <h2>{savedOnly ? "No saved events here" : "No matching events"}</h2>
        <p>
          {savedOnly
            ? "Tap the heart on an event to keep it here on this device."
            : "Try another name, venue or category."}
        </p>
        <Link to="/events" className="cta">
          Browse all events
        </Link>
      </div>
    );
  return (
    <>
      {failed && (
        <p role="alert">
          Storage unavailable. Changes will only last on this page.
        </p>
      )}
      <div className="event-grid">
        {list.map((event) => {
          const saved = ids.includes(event.id);
          const seats = getAdjustedAvailableSeats(event);
          return (
            <article key={event.id} className="listing">
              <Link to={"/events/" + event.id}>
                <div className="cover">
                  <Poster event={event} />
                  <span>{event.category}</span>
                </div>
                <time dateTime={event.start_datetime}>
                  {localDate(event.start_datetime)}
                </time>
                <h3>{event.name}</h3>
                <p>
                  <MapPin />
                  {event.venue}
                </p>
                <div className="price">
                  {seats > 0
                    ? (event.id === eclipse ? "From " : "") +
                      money(event.id, event.ticket_price)
                    : "Sold out"}
                  <ArrowUpRight />
                </div>
              </Link>
              <button
                className="favorite"
                aria-label={(saved ? "Unsave " : "Save ") + event.name}
                aria-pressed={saved}
                onClick={() => toggle(event.id)}
              >
                <Heart weight={saved ? "fill" : "regular"} />
              </button>
            </article>
          );
        })}
      </div>
    </>
  );
}
