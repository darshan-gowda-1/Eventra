import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "../src/lib/auth";
import { LoginPage } from "../src/pages/LoginPage";
import { BookingsPage } from "../src/pages/BookingsPage";
import { AdminDashboardPage } from "../src/pages/AdminDashboardPage";
import { NotFoundPage } from "../src/pages/NotFoundPage";

function renderWithProviders(ui: React.ReactElement, initialRoute = "/") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter initialEntries={[initialRoute]}>{ui}</MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

describe("EVENTRA frontend", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders login form with email and password fields", () => {
    global.fetch = vi
      .fn()
      .mockResolvedValue({ ok: false, status: 401, json: async () => null });
    renderWithProviders(<LoginPage />, "/login");
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /sign in/i }),
    ).toBeInTheDocument();
  });

  it("renders BookingsPage with Cancel booking button (not Cancel & refund)", async () => {
    global.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/auth/refresh")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            user: { id: "u-1", role: "CUSTOMER" },
            access_token: "test",
          }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({
          items: [
            {
              id: "b-1",
              booking_reference: "EVT-TEST-1001",
              user_id: "u-1",
              event_id: "e-1",
              ticket_quantity: 2,
              unit_price_snapshot: "50.00",
              total_price: "100.00",
              status: "CONFIRMED",
              booked_at: "2026-12-12T10:00:00Z",
              cancelled_at: null,
              can_cancel: true,
              event: {
                id: "e-1",
                event_code: "EVT-101",
                name: "Systems Summit",
                venue: "Main Hall",
                category: "Conference",
                start_datetime: "2099-01-10T10:00:00Z",
                end_datetime: "2099-01-10T18:00:00Z",
              },
            },
          ],
          total: 1,
          page: 1,
          page_size: 12,
        }),
      });
    });

    renderWithProviders(<BookingsPage />, "/bookings");
    await waitFor(
      () => expect(screen.getByText("Systems Summit")).toBeInTheDocument(),
      { timeout: 5000 },
    );
    expect(
      screen.getByRole("button", { name: "Cancel booking" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /refund/i }),
    ).not.toBeInTheDocument();
  });

  it("displays Booking value label on AdminDashboardPage (not Total revenue)", async () => {
    global.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/admin/analytics")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            total_events: 4,
            available_seats: 42,
            confirmed_bookings: 10,
            cancelled_bookings: 2,
            confirmed_revenue: "450.00",
          }),
        });
      }
      if (url.includes("/events")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ items: [], total: 0, page: 1, page_size: 20 }),
        });
      }
      return Promise.resolve({
        ok: false,
        status: 401,
        json: async () => null,
      });
    });

    renderWithProviders(<AdminDashboardPage />, "/admin");
    await waitFor(() =>
      expect(screen.getByText("$450.00")).toBeInTheDocument(),
    );
    expect(screen.getByText("Booking value")).toBeInTheDocument();
    expect(screen.queryByText(/total revenue/i)).not.toBeInTheDocument();
  });

  it("renders custom 404 page with link back home", () => {
    global.fetch = vi
      .fn()
      .mockResolvedValue({ ok: false, status: 401, json: async () => null });
    renderWithProviders(<NotFoundPage />, "/does-not-exist");
    expect(screen.getByText("404")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /back to home/i }),
    ).toBeInTheDocument();
  });
});
