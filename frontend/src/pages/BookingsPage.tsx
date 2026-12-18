import { locked } from "../lib/seats";
import { useNow } from "../lib/useNow";
import { useAuth } from "../lib/session";
import { useState } from "react";
import { Link } from "react-router-dom";
import {
  useInfiniteQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { Ticket } from "@phosphor-icons/react";
import { fetchMyBookings, cancelBooking } from "../lib/api";
import { loadLocalBookings, cancelLocalBooking } from "../lib/catalog";
import { PremiumTicketPass } from "../components/PremiumTicketPass";

export function BookingsPage() {
  const now = useNow();
  const { user, isLoading: restoring } = useAuth();
  const queryClient = useQueryClient();
  const [localBookings, setLocalBookings] = useState(loadLocalBookings);

  const {
    data,
    isLoading,
    isError,
    refetch,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ["bookings", user?.id],
    enabled: !!user,
    initialPageParam: 1,
    queryFn: ({ pageParam }) => fetchMyBookings(pageParam),
    getNextPageParam: (p) =>
      p.page * p.page_size < p.total ? p.page + 1 : undefined,
    retry: false,
  });

  const cancelMutation = useMutation({
    mutationFn: async (bookingId: string) => {
      if (bookingId.startsWith("local-")) {
        await locked(() => cancelLocalBooking(bookingId));
        setLocalBookings(loadLocalBookings());
        return;
      }
      await cancelBooking(bookingId);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["bookings"] });
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["event"] });
      queryClient.invalidateQueries({ queryKey: ["seats"] });
    },
  });

  const bookings = [
    ...localBookings.filter((b) => b.user_id === (user?.id ?? "guest")),
    ...(data?.pages.flatMap((p) => p.items) ?? []),
  ];

  return (
    <div className="min-h-screen bg-[#0c0e0d] text-[#faf9f8] pt-28 pb-24 px-6">
      <div className="max-w-4xl mx-auto space-y-10">
        <div className="border-b border-white/10 pb-6 space-y-2">
          <p className="caption-4 uppercase tracking-[0.2em] text-[#cbff45]">
            Ticket wallet
          </p>
          <h1 className="heading-2">My bookings</h1>
          <p className="body-6 text-[#faf9f8]/60">
            {user
              ? "You can cancel confirmed tickets before the event starts."
              : "Demo tickets are saved in this browser. Sign in to see account bookings."}
          </p>
        </div>

        {!user && (
          <Link className="cta" to="/login">
            Sign in
          </Link>
        )}
        {isError && (
          <button onClick={() => refetch()} role="alert">
            Couldn’t load your bookings. Retry
          </button>
        )}
        {cancelMutation.isError && (
          <p role="alert">{cancelMutation.error.message}</p>
        )}
        {(isLoading || restoring) && bookings.length === 0 && (
          <div className="space-y-6" aria-busy="true">
            {[1, 2].map((n) => (
              <div
                key={n}
                className="h-44 rounded-2xl border border-white/10 animate-pulse"
              />
            ))}
          </div>
        )}

        {!restoring && !isLoading && !isError && bookings.length === 0 && (
          <div className="border border-white/10 p-12 text-center space-y-4">
            <Ticket
              size={32}
              className="mx-auto text-[#cbff45]"
              aria-hidden="true"
            />
            <h2 className="heading-4">No bookings yet</h2>
            <p className="body-6 text-[#faf9f8]/60">
              Browse upcoming events to reserve your first seats.
            </p>
            <Link
              to="/events"
              className="inline-block px-6 py-2.5 rounded-full cta text-xs font-semibold"
            >
              Browse upcoming events
            </Link>
          </div>
        )}

        {bookings.length > 0 && (
          <div className="space-y-8">
            {bookings.map((booking) => (
              <PremiumTicketPass
                key={booking.id}
                booking={booking}
                action={
                  booking.can_cancel &&
                  new Date(booking.event.start_datetime).getTime() > now &&
                  booking.status === "CONFIRMED" ? (
                    <button
                      type="button"
                      disabled={cancelMutation.isPending}
                      onClick={() => {
                        if (
                          booking.id.startsWith("local-") ||
                          window.confirm(
                            "Cancel your booking for " +
                              booking.event.name +
                              "?",
                          )
                        )
                          cancelMutation.mutate(booking.id);
                      }}
                      className="px-4 py-2 rounded-full border border-white/20 text-xs text-[#faf9f8] hover:border-[#cbff45] hover:text-[#cbff45] transition-colors"
                    >
                      Cancel booking
                    </button>
                  ) : undefined
                }
              />
            ))}
          </div>
        )}
        {hasNextPage && (
          <button
            className="cta"
            onClick={() => fetchNextPage()}
            disabled={isFetchingNextPage}
          >
            Load older bookings
          </button>
        )}
      </div>
    </div>
  );
}
