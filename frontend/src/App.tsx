import {
  BrowserRouter,
  HashRouter,
  Routes,
  Route,
  Navigate,
  useLocation,
} from "react-router-dom";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, useEffect, type ReactNode } from "react";
import { AuthProvider } from "./lib/auth";
import { useAuth } from "./lib/session";
import { Navbar } from "./components/Navbar";
import { Footer } from "./components/Footer";
import { LandingPage } from "./pages/LandingPage";
import { EventsPage } from "./pages/EventsPage";

import { LegalPage } from "./pages/LegalPage";
import { NotFoundPage } from "./pages/NotFoundPage";

const StadiumPage = lazy(() =>
  import("./pages/StadiumPage").then((m) => ({ default: m.StadiumPage })),
);
const LoginPage = lazy(() =>
  import("./pages/LoginPage").then((m) => ({ default: m.LoginPage })),
);
const AdminDashboardPage = lazy(() =>
  import("./pages/AdminDashboardPage").then((m) => ({
    default: m.AdminDashboardPage,
  })),
);
const AdminEventsPage = lazy(() =>
  import("./pages/AdminEventsPage").then((m) => ({
    default: m.AdminEventsPage,
  })),
);
const EventDetailPage = lazy(() =>
  import("./pages/EventDetailPage").then((m) => ({
    default: m.EventDetailPage,
  })),
);
const BookingsPage = lazy(() =>
  import("./pages/BookingsPage").then((m) => ({ default: m.BookingsPage })),
);
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
});

function ProtectedRoute({
  children,
  requireAdmin = false,
}: {
  children: ReactNode;
  requireAdmin?: boolean;
}) {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="min-h-screen bg-[#0c0e0d] flex items-center justify-center">
        <p className="caption-3 font-mono text-[#cbff45]">
          Restoring session...
        </p>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (requireAdmin && user.role !== "ADMIN") {
    return <Navigate to="/events" replace />;
  }

  return <>{children}</>;
}

function AppShell() {
  const { user, logout } = useAuth();
  const location = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [location.pathname]);
  if (location.pathname === "/stadium")
    return <StadiumPage signedIn={!!user} />;

  return (
    <div className="min-h-screen flex flex-col bg-[#0c0e0d] text-[#faf9f8]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-50 focus:px-3 focus:py-2 focus:rounded-lg focus:bg-[#cbff45] focus:text-[#0c0e0d] button-sm"
      >
        Skip to content
      </a>

      <Navbar
        key={location.pathname}
        userEmail={user?.email ?? null}
        userRole={user?.role ?? null}
        onLogout={logout}
      />

      <main id="main-content" className="flex-1">
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/saved" element={<EventsPage savedOnly />} />
          <Route path="/discover" element={<LandingPage />} />
          <Route path="/events" element={<EventsPage />} />
          <Route
            path="/events/:eventId"
            element={<EventDetailPage key={location.pathname} />}
          />
          <Route path="/bookings" element={<BookingsPage />} />
          <Route
            path="/admin"
            element={
              <ProtectedRoute requireAdmin>
                <AdminDashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/events"
            element={
              <ProtectedRoute requireAdmin>
                <AdminEventsPage />
              </ProtectedRoute>
            }
          />
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/privacy"
            element={
              <LegalPage
                title="Privacy policy"
                subtitle="How EVENTRA handles account, session, and booking data."
                sections={[
                  {
                    heading: "1. Account information we collect",
                    body: "When you register an account, EVENTRA stores your full name, normalized email address, role (Customer or Admin), and a one-way Argon2id password hash in PostgreSQL. Plaintext passwords are never stored or logged.",
                  },
                  {
                    heading: "2. Session and cookie handling",
                    body: "Short-lived JWT access tokens are held only in React memory. Session persistence uses an HttpOnly, SameSite=Lax refresh cookie rotated by the backend on /api/auth/refresh and revoked on /api/auth/logout.",
                  },
                  {
                    heading: "3. Booking records and demo mode",
                    body: "When booking against the backend, EVENTRA stores your booking reference, seat numbers, ticket quantity, unit price snapshot, total price, and timestamps. Demo bookings and saved events stay in this browser’s local storage. Stadium demo tickets are local simulations. Seat views are illustrative. No payment card numbers, CVVs, or banking credentials are collected.",
                  },
                  {
                    heading: "4. Support and data requests",
                    body: "For account questions, data deletion requests, or privacy inquiries, contact darshangowdads647@gmail.com.",
                  },
                ]}
              />
            }
          />
          <Route
            path="/terms"
            element={
              <LegalPage
                title="Terms of service"
                subtitle="Rules governing reservations, cancellations, and demos."
                sections={[
                  {
                    heading: "1. Reservations and pricing",
                    body: "All backend ticket reservations are processed inside PostgreSQL transactions using row-level locks (SELECT ... FOR UPDATE) and an idempotency key. Ticket totals are computed as unit ticket price multiplied by quantity and snapshotted at confirmation.",
                  },
                  {
                    heading: "2. Cancellation and refund terms",
                    body: "You may cancel a confirmed booking before the event start time from the My Bookings page. Cancellation immediately updates the booking status to CANCELLED and restores the reserved seats to the available pool. Because no real financial payment gateway is integrated here, no real financial payment is charged and no monetary refund is processed.",
                  },
                  {
                    heading: "3. Acceptable use",
                    body: "Users must not attempt to bypass authentication, rate limits, CSRF origin checks, or seat capacity constraints.",
                  },
                  {
                    heading: "4. Support contact",
                    body: "For support or questions regarding these terms, contact darshangowdads647@gmail.com.",
                  },
                ]}
              />
            }
          />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </main>

      <Footer />
    </div>
  );
}

export function App() {
  const Router =
    import.meta.env.MODE === "offline" ? HashRouter : BrowserRouter;
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <Router>
          <Suspense
            fallback={
              <div className="loader" role="status">
                Loading EVENTRA…
              </div>
            }
          >
            <AppShell />
          </Suspense>
        </Router>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
