import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Plus,
  Trash,
  ArrowLeft,
  CalendarBlank,
  MapPin,
  X,
} from "@phosphor-icons/react";
import { apiFetch, fetchUpcomingEvents } from "../lib/api";

const INITIAL_FORM = {
  event_code: "",
  name: "",
  description: "",
  image_url: "",
  venue: "",
  category: "Conference",
  start_datetime: "",
  end_datetime: "",
  ticket_price: "50.00",
  total_seats: 100,
};

export function AdminEventsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState(INITIAL_FORM);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["events", "admin", search],
    queryFn: () =>
      fetchUpcomingEvents({
        name: search.trim() || undefined,
        page_size: 50,
      }),
    retry: false,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch("/events", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          image_url: form.image_url.trim() || null,
          start_datetime: new Date(form.start_datetime).toISOString(),
          end_datetime: new Date(form.end_datetime).toISOString(),
          total_seats: Number(form.total_seats),
        }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["admin"] });
      setForm(INITIAL_FORM);
      setShowCreate(false);
      setFeedback("Event created.");
      setTimeout(() => setFeedback(null), 3000);
    },
    onError: (err) => {
      setFeedback(
        err instanceof Error ? err.message : "Failed to create event.",
      );
    },
  });

  const addSeatsMutation = useMutation({
    mutationFn: (eventId: string) =>
      apiFetch(`/events/${eventId}/add-seats`, {
        method: "POST",
        body: JSON.stringify({ additional_seats: 10 }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["admin"] });
      queryClient.invalidateQueries({ queryKey: ["event"] });
      setFeedback("Added 10 seats to event capacity.");
      setTimeout(() => setFeedback(null), 3000);
    },
    onError: (err) => {
      setFeedback(err instanceof Error ? err.message : "Failed to add seats.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (eventId: string) =>
      apiFetch(`/events/${eventId}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["admin"] });
      setFeedback("Event deleted.");
      setTimeout(() => setFeedback(null), 3000);
    },
    onError: (err) => {
      setFeedback(
        err instanceof Error
          ? err.message
          : "Could not delete event (may have bookings).",
      );
    },
  });

  const handleCreateSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (
      !form.event_code.trim() ||
      !form.name.trim() ||
      !form.venue.trim() ||
      !form.start_datetime ||
      !form.end_datetime
    ) {
      setFeedback("Fill in code, name, venue, start time, and end time.");
      return;
    }
    createMutation.mutate();
  };

  const events = data?.items ?? [];

  return (
    <div className="relative min-h-screen bg-[#0c0e0d] text-[#faf9f8] pt-28 pb-24 px-6 overflow-hidden">
      <img
        src="/admin-bg.webp"
        alt=""
        aria-hidden="true"
        className="fixed inset-0 w-full h-full object-cover object-center opacity-40 pointer-events-none"
      />
      <div
        aria-hidden="true"
        className="fixed inset-0 bg-gradient-to-b from-[#0c0e0d]/55 via-[#0c0e0d]/75 to-[#0c0e0d] pointer-events-none"
      />
      <div className="relative z-10 max-w-[1400px] mx-auto space-y-8">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 border-b border-white/10 pb-8">
          <div className="space-y-2">
            <Link
              to="/admin"
              className="caption-4 inline-flex items-center gap-2 text-[#faf9f8]/60 hover:text-[#cbff45]"
            >
              <ArrowLeft size={14} aria-hidden="true" />
              <span>Back to dashboard</span>
            </Link>
            <h1 className="heading-2 text-[#faf9f8]">Event management</h1>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter by name"
              className="w-full sm:w-64 px-4 py-2 rounded-full bg-white/[0.04] border border-white/15 text-xs text-[#faf9f8] placeholder:text-[#faf9f8]/40 focus:outline-none focus-visible:ring-1 focus-visible:ring-[#cbff45]"
            />
            <button
              type="button"
              onClick={() => setShowCreate((prev) => !prev)}
              className="inline-flex items-center gap-2 px-5 py-2 rounded-full cta text-xs font-semibold"
            >
              {showCreate ? (
                <X size={14} aria-hidden="true" />
              ) : (
                <Plus size={14} aria-hidden="true" />
              )}
              <span>{showCreate ? "Close" : "Create event"}</span>
            </button>
          </div>
        </div>

        {feedback && (
          <div
            role="status"
            className="border border-[#cbff45]/40 bg-[#cbff45]/10 px-4 py-2.5 text-xs text-[#cbff45]"
          >
            {feedback}
          </div>
        )}

        {showCreate && (
          <form
            onSubmit={handleCreateSubmit}
            className="border border-white/15 bg-white/[0.02] p-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4"
          >
            <div className="space-y-1">
              <label htmlFor="ev-code" className="caption-4 text-[#faf9f8]/70">
                Event code
              </label>
              <input
                id="ev-code"
                type="text"
                value={form.event_code}
                onChange={(e) =>
                  setForm((f) => ({ ...f, event_code: e.target.value }))
                }
                placeholder="EVT-701"
                className="w-full px-3 py-2 bg-[#171b18] border border-white/15 text-xs text-[#faf9f8]"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="ev-name" className="caption-4 text-[#faf9f8]/70">
                Name
              </label>
              <input
                id="ev-name"
                type="text"
                value={form.name}
                onChange={(e) =>
                  setForm((f) => ({ ...f, name: e.target.value }))
                }
                placeholder="Autumn Jazz Evening"
                className="w-full px-3 py-2 bg-[#171b18] border border-white/15 text-xs text-[#faf9f8]"
              />
            </div>
            <div className="space-y-1">
              <label className="block text-sm">
                Event image URL (optional)
                <input
                  type="url"
                  placeholder="https://…"
                  value={form.image_url}
                  onChange={(e) =>
                    setForm({ ...form, image_url: e.target.value })
                  }
                  className="block rounded-md p-3 w-full bg-white/10 my-2"
                />
              </label>
              <label className="block text-sm">
                Description
                <textarea
                  value={form.description}
                  onChange={(e) =>
                    setForm({ ...form, description: e.target.value })
                  }
                  className="block rounded-md p-3 w-full bg-white/10 my-2"
                />
              </label>
              <label htmlFor="ev-venue" className="caption-4 text-[#faf9f8]/70">
                Venue
              </label>
              <input
                id="ev-venue"
                type="text"
                value={form.venue}
                onChange={(e) =>
                  setForm((f) => ({ ...f, venue: e.target.value }))
                }
                placeholder="City Hall, Bengaluru"
                className="w-full px-3 py-2 bg-[#171b18] border border-white/15 text-xs text-[#faf9f8]"
              />
            </div>
            <div className="space-y-1">
              <label
                htmlFor="ev-category"
                className="caption-4 text-[#faf9f8]/70"
              >
                Category
              </label>
              <select
                id="ev-category"
                value={form.category}
                onChange={(e) =>
                  setForm((f) => ({ ...f, category: e.target.value }))
                }
                className="w-full px-3 py-2 bg-[#171b18] border border-white/15 text-xs text-[#faf9f8]"
              >
                <option value="Technology">Technology</option>
                <option value="Music">Music</option>
                <option value="Design">Design</option>
                <option value="Conference">Conference</option>
                <option value="Workshop">Workshop</option>
                <option value="Concert">Concert</option>
                <option value="Meetup">Meetup</option>
              </select>
            </div>
            <div className="space-y-1">
              <label htmlFor="ev-start" className="caption-4 text-[#faf9f8]/70">
                Start time
              </label>
              <input
                id="ev-start"
                type="datetime-local"
                value={form.start_datetime}
                onChange={(e) =>
                  setForm((f) => ({ ...f, start_datetime: e.target.value }))
                }
                className="w-full px-3 py-2 bg-[#171b18] border border-white/15 text-xs text-[#faf9f8]"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="ev-end" className="caption-4 text-[#faf9f8]/70">
                End time
              </label>
              <input
                id="ev-end"
                type="datetime-local"
                value={form.end_datetime}
                onChange={(e) =>
                  setForm((f) => ({ ...f, end_datetime: e.target.value }))
                }
                className="w-full px-3 py-2 bg-[#171b18] border border-white/15 text-xs text-[#faf9f8]"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="ev-price" className="caption-4 text-[#faf9f8]/70">
                Ticket price ($)
              </label>
              <input
                id="ev-price"
                type="number"
                step="0.01"
                min="0"
                value={form.ticket_price}
                onChange={(e) =>
                  setForm((f) => ({ ...f, ticket_price: e.target.value }))
                }
                className="w-full px-3 py-2 bg-[#171b18] border border-white/15 text-xs text-[#faf9f8]"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="ev-seats" className="caption-4 text-[#faf9f8]/70">
                Total seats
              </label>
              <input
                id="ev-seats"
                type="number"
                min="1"
                value={form.total_seats}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    total_seats: Number(e.target.value) || 1,
                  }))
                }
                className="w-full px-3 py-2 bg-[#171b18] border border-white/15 text-xs text-[#faf9f8]"
              />
            </div>
            <div className="flex items-end">
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="w-full py-2 rounded-full bg-[#cbff45] text-[#0c0e0d] text-xs font-semibold disabled:opacity-40"
              >
                {createMutation.isPending ? "Creating..." : "Save event"}
              </button>
            </div>
          </form>
        )}

        {isError && (
          <button className="cta" onClick={() => refetch()}>
            Couldn’t load events. Retry
          </button>
        )}
        <div className="overflow-x-auto border border-white/10">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-white/10 bg-white/[0.02] caption-4 uppercase tracking-[0.14em] text-[#faf9f8]/55">
                <th className="py-4 px-5">Code</th>
                <th className="py-4 px-5">Event</th>
                <th className="py-4 px-5">Venue & Date</th>
                <th className="py-4 px-5">Category</th>
                <th className="py-4 px-5">Price</th>
                <th className="py-4 px-5">Seats</th>
                <th className="py-4 px-5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/10 text-sm">
              {isLoading ? (
                <tr>
                  <td
                    colSpan={7}
                    className="py-8 text-center text-[#faf9f8]/50"
                  >
                    Loading events...
                  </td>
                </tr>
              ) : events.length === 0 ? (
                <tr>
                  <td
                    colSpan={7}
                    className="py-8 text-center text-[#faf9f8]/50"
                  >
                    No events found.
                  </td>
                </tr>
              ) : (
                events.map((event) => (
                  <tr
                    key={event.id}
                    className="hover:bg-white/[0.02] transition-colors"
                  >
                    <td className="py-4 px-5 font-mono text-xs text-[#cbff45]">
                      {event.event_code}
                    </td>
                    <td className="py-4 px-5 font-medium text-[#faf9f8]">
                      {event.name}
                    </td>
                    <td className="py-4 px-5 text-xs text-[#faf9f8]/60 space-y-1">
                      <div className="flex items-center gap-1.5">
                        <MapPin
                          size={12}
                          className="text-[#cbff45]"
                          aria-hidden="true"
                        />
                        <span>{event.venue}</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <CalendarBlank
                          size={12}
                          className="text-[#cbff45]"
                          aria-hidden="true"
                        />
                        <span>
                          {new Date(event.start_datetime).toLocaleDateString()}
                        </span>
                      </div>
                    </td>
                    <td className="py-4 px-5">
                      <span className="caption-4 uppercase tracking-wider text-[#cbff45]">
                        {event.category}
                      </span>
                    </td>
                    <td className="py-4 px-5 font-mono text-xs">
                      ${event.ticket_price}
                    </td>
                    <td className="py-4 px-5 font-mono text-xs">
                      {event.available_seats} / {event.total_seats}
                    </td>
                    <td className="py-4 px-5 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          disabled={addSeatsMutation.isPending}
                          onClick={() => addSeatsMutation.mutate(event.id)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full border border-white/20 text-xs text-[#faf9f8] hover:border-[#cbff45] hover:text-[#cbff45] transition-colors"
                        >
                          <Plus size={12} aria-hidden="true" />
                          <span>+10 seats</span>
                        </button>
                        <button
                          type="button"
                          disabled={deleteMutation.isPending}
                          onClick={() => {
                            if (window.confirm("Delete " + event.name + "?"))
                              deleteMutation.mutate(event.id);
                          }}
                          aria-label={`Delete ${event.name}`}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full border border-white/20 text-xs text-[#faf9f8]/70 hover:border-[#cbff45] hover:text-[#cbff45] transition-colors"
                        >
                          <Trash size={12} aria-hidden="true" />
                          <span>Delete</span>
                        </button>
                        <Link
                          to={`/events/${event.id}`}
                          className="px-3 py-1.5 rounded-full bg-white/10 text-xs text-[#faf9f8] hover:bg-[#cbff45] hover:text-[#0c0e0d] transition-colors"
                        >
                          View
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
