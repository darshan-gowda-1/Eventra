import { Link, useSearchParams } from "react-router-dom";
import { MagnifyingGlass, MapPin } from "@phosphor-icons/react";
import { EventGrid } from "../components/EventGrid";
import { useProgram } from "../lib/program";
export function EventsPage({ savedOnly = false }: { savedOnly?: boolean }) {
  const [params, set] = useSearchParams();
  const { items, query, loading, demo } = useProgram();
  function update(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    set(next, { replace: true });
  }
  const search = params.get("search") || "",
    venue = params.get("venue") || "",
    category = params.get("category") || "";
  const match = (text: string, q: string) =>
    text.toLowerCase().includes(q.trim().toLowerCase());
  const events = items.filter(
    (e) =>
      match([e.name, e.venue, e.event_code].join(" "), search) &&
      match(e.venue, venue) &&
      (!category || e.category === category),
  );
  return (
    <div className="season">
      <div className="wrap listings">
        <p className="label">
          {savedOnly
            ? "On this device"
            : demo
              ? "Demo catalog"
              : "Live catalog"}
        </p>
        <h1 className="heading-2">
          {savedOnly ? "Saved events" : "Upcoming events"}
        </h1>
        {!savedOnly && (
          <div className="filters">
            <label>
              <MagnifyingGlass />
              <input
                type="search"
                aria-label="Search events"
                placeholder="Event or artist"
                value={search}
                onChange={(e) => update("search", e.target.value)}
              />
            </label>
            <label>
              <MapPin />
              <input
                type="search"
                aria-label="City or venue"
                placeholder="City or venue"
                value={venue}
                onChange={(e) => update("venue", e.target.value)}
              />
            </label>
            <select
              value={category}
              aria-label="Filter by category"
              onChange={(e) => update("category", e.target.value)}
            >
              <option value="">All categories</option>
              {Array.from(new Set(items.map((e) => e.category)))
                .sort()
                .map((c) => (
                  <option key={c}>{c}</option>
                ))}
            </select>
            {params.size > 0 && (
              <button onClick={() => set({})}>Reset filters</button>
            )}
          </div>
        )}
        {query.isError ? (
          <button className="cta" onClick={() => query.refetch()}>
            Couldn’t load events. Retry
          </button>
        ) : (
          <EventGrid loading={loading} events={events} savedOnly={savedOnly} />
        )}
        {query.hasNextPage && (
          <button
            className="cta mt-6"
            disabled={query.isFetchingNextPage}
            onClick={() => query.fetchNextPage()}
          >
            Load more events
          </button>
        )}
        {!savedOnly && (
          <Link to="/stadium" className="venue-banner">
            <span>Eclipse World Tour</span>Explore the 3D stadium →
          </Link>
        )}
      </div>
    </div>
  );
}
