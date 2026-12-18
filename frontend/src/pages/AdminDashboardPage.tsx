import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Ticket,
  CurrencyDollar,
  CalendarBlank,
  Users,
  ArrowRight,
  CheckCircle,
} from "@phosphor-icons/react";
import { apiFetch, fetchUpcomingEvents } from "../lib/api";

interface AdminOverview {
  total_events: number;
  available_seats: number;
  confirmed_bookings: number;
  cancelled_bookings: number;
  confirmed_revenue: string;
}

export function AdminDashboardPage() {
  const {
    data: overview,
    isError: failed,
    refetch: retrySummary,
  } = useQuery({
    queryKey: ["admin", "overview"],
    queryFn: () => apiFetch<AdminOverview>("/admin/analytics"),
    retry: false,
  });

  const {
    data: eventsData,
    isError: listFailed,
    refetch: retryList,
    isLoading,
  } = useQuery({
    queryKey: ["events", "admin"],
    queryFn: () => fetchUpcomingEvents({ page_size: 20 }),
    retry: false,
  });

  const events = eventsData?.items ?? [];
  return (
    <div className="relative min-h-screen bg-[#0c0e0d] text-[#faf9f8] pt-28 pb-24 px-6 overflow-hidden">
      {/* Colorful Atmospheric Background */}
      <img
        src="/admin-bg.webp"
        alt=""
        aria-hidden="true"
        className="fixed inset-0 w-full h-full object-cover object-center opacity-45 pointer-events-none"
      />
      <div
        aria-hidden="true"
        className="fixed inset-0 bg-gradient-to-b from-[#0c0e0d]/55 via-[#0c0e0d]/70 to-[#0c0e0d] pointer-events-none"
      />

      <div className="relative z-10 max-w-[1400px] mx-auto space-y-10">
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 border-b border-white/15 pb-8">
          <div className="space-y-2">
            <p className="caption-4 uppercase tracking-[0.2em] text-[#cbff45]">
              Admin studio
            </p>
            <h1 className="heading-2 text-[#faf9f8]">Operations dashboard</h1>
          </div>
          <Link
            to="/admin/events"
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full cta text-xs font-semibold shadow-lg"
          >
            <span>Manage events</span>
            <ArrowRight size={14} weight="bold" aria-hidden="true" />
          </Link>
        </div>

        {(failed || listFailed) && (
          <button
            className="cta"
            onClick={() => {
              retrySummary();
              retryList();
            }}
          >
            Some dashboard data is unavailable. Retry
          </button>
        )}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          <div className="rounded-2xl p-7 space-y-3 bg-white/[0.06] backdrop-blur-xl border border-white/15 shadow-[0_12px_40px_rgba(0,0,0,0.4)]">
            <CalendarBlank
              size={22}
              className="text-[#A78BFA]"
              aria-hidden="true"
            />
            <p className="font-serif-display text-4xl text-[#faf9f8]">
              {overview?.total_events ?? "—"}
            </p>
            <p className="caption-4 text-[#faf9f8]/65">Total events</p>
          </div>
          <div className="rounded-2xl p-7 space-y-3 bg-white/[0.06] backdrop-blur-xl border border-white/15 shadow-[0_12px_40px_rgba(0,0,0,0.4)]">
            <Ticket size={22} className="text-[#38BDF8]" aria-hidden="true" />
            <p className="font-serif-display text-4xl text-[#faf9f8]">
              {overview?.confirmed_bookings ?? "—"}
            </p>
            <p className="caption-4 text-[#faf9f8]/65">Confirmed bookings</p>
          </div>
          <div className="rounded-2xl p-7 space-y-3 bg-white/[0.06] backdrop-blur-xl border border-white/15 shadow-[0_12px_40px_rgba(0,0,0,0.4)]">
            <Users size={22} className="text-[#F472B6]" aria-hidden="true" />
            <p className="font-serif-display text-4xl text-[#faf9f8]">
              {overview?.available_seats ?? "—"}
            </p>
            <p className="caption-4 text-[#faf9f8]/65">Seats remaining</p>
          </div>
          <div className="rounded-2xl p-7 space-y-3 bg-white/[0.06] backdrop-blur-xl border border-white/15 shadow-[0_12px_40px_rgba(0,0,0,0.4)]">
            <CurrencyDollar
              size={22}
              className="text-[#cbff45]"
              aria-hidden="true"
            />
            <p className="font-serif-display text-3xl text-[#cbff45] tabular-nums">
              {overview ? "$" + overview.confirmed_revenue : "—"}
            </p>
            <p className="caption-4 text-[#faf9f8]/65">Booking value</p>
          </div>
        </div>

        {/* Occupancy Breakdown */}
        <div className="rounded-2xl border border-white/15 bg-white/[0.05] backdrop-blur-xl p-8 space-y-6 shadow-[0_16px_48px_rgba(0,0,0,0.4)]">
          <div className="flex items-center justify-between border-b border-white/10 pb-4">
            <h2 className="heading-4 text-[#faf9f8]">Event occupancy</h2>
            <CheckCircle
              size={18}
              className="text-[#cbff45]"
              aria-hidden="true"
            />
          </div>
          {isLoading ? (
            <div className="h-24 bg-white/5 animate-pulse rounded-xl" />
          ) : events.length === 0 ? (
            <p className="body-6 text-[#faf9f8]/60">
              {listFailed
                ? "Event data is unavailable."
                : "No upcoming events."}
            </p>
          ) : (
            <div className="space-y-4">
              {events.map((event) => {
                const filled = event.total_seats - event.available_seats;
                const pct = Math.min(
                  100,
                  Math.round((filled / Math.max(1, event.total_seats)) * 100),
                );
                return (
                  <div key={event.id} className="space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-[#faf9f8] font-medium">
                        {event.name}
                      </span>
                      <span className="font-mono text-[#faf9f8]/70">
                        {filled} / {event.total_seats} ({pct}%)
                      </span>
                    </div>
                    <div className="h-2 w-full bg-white/10 rounded-full overflow-hidden">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-[#A78BFA] via-[#38BDF8] to-[#cbff45]"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
