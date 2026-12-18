export interface EventItem {
  id: string;
  event_code: string;
  name: string;
  description: string;
  venue: string;
  category: string;
  start_datetime: string;
  end_datetime: string;
  ticket_price: string;
  total_seats: number;
  available_seats: number;
  image_url: string | null;
  is_sold_out: boolean;
  has_started: boolean;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface BookingEventSummary {
  id: string;
  event_code: string;
  name: string;
  venue: string;
  category: string;
  start_datetime: string;
  end_datetime: string;
}

export interface BookingItem {
  id: string;
  booking_reference: string;
  user_id: string;
  event_id: string;
  ticket_quantity: number;
  seat_numbers?: number[];
  unit_price_snapshot: string;
  total_price: string;
  status: "CONFIRMED" | "CANCELLED";
  booked_at: string;
  cancelled_at: string | null;
  can_cancel: boolean;
  event: BookingEventSummary;
}

export interface AuthUser {
  id: string;
  full_name: string;
  email: string;
  role: "CUSTOMER" | "ADMIN";
  created_at: string;
}

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

let accessToken: string | null = null;

export function setAccessToken(token: string | null) {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

function extractErrorMessage(
  payload: unknown,
  status: number,
): { message: string; code?: string } {
  if (payload && typeof payload === "object") {
    const obj = payload as Record<string, unknown>;
    if (obj.error && typeof obj.error === "object") {
      const errObj = obj.error as Record<string, unknown>;
      const code = typeof errObj.code === "string" ? errObj.code : undefined;
      if (
        errObj.details &&
        typeof errObj.details === "object" &&
        Array.isArray((errObj.details as Record<string, unknown>).errors)
      ) {
        const list = (errObj.details as { errors: { message?: string }[] })
          .errors;
        if (list.length > 0 && typeof list[0]?.message === "string") {
          return { message: list[0].message, code };
        }
      }
      if (typeof errObj.message === "string") {
        return { message: errObj.message, code };
      }
    }
    if (typeof obj.detail === "string") {
      return { message: obj.detail };
    }
  }
  if (status === 502 || status === 503 || status === 504) {
    return {
      message:
        "Backend server is waking up or unreachable. Please wait a few seconds and try again.",
    };
  }
  return { message: `Request failed with status ${status}.` };
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  const res = await fetch(`/api${path}`, {
    ...init,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    const payload = await res.json().catch(() => null);
    const { message, code } = extractErrorMessage(payload, res.status);
    throw new ApiError(message, res.status, code);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return res.json() as Promise<T>;
}

export async function fetchUpcomingEvents(params?: {
  page?: number;
  page_size?: number;
  name?: string;
  venue?: string;
  category?: string;
}): Promise<PaginatedResponse<EventItem>> {
  const qs = new URLSearchParams();
  if (params?.page) qs.set("page", String(params.page));
  if (params?.page_size) qs.set("page_size", String(params.page_size));
  if (params?.name) qs.set("name", params.name);
  if (params?.venue) qs.set("venue", params.venue);
  if (params?.category) qs.set("category", params.category);
  const query = qs.toString();
  return apiFetch<PaginatedResponse<EventItem>>(
    `/events${query ? `?${query}` : ""}`,
  );
}

export async function fetchEventById(eventId: string): Promise<EventItem> {
  return apiFetch<EventItem>(`/events/${eventId}`);
}

export async function createBooking(
  eventId: string,
  seat_numbers: number[],
  idempotencyKey: string,
): Promise<BookingItem> {
  return apiFetch<BookingItem>(`/events/${eventId}/book`, {
    method: "POST",
    headers: {
      "Idempotency-Key": idempotencyKey,
    },
    body: JSON.stringify({ tickets: seat_numbers.length, seat_numbers }),
  });
}

export async function fetchMyBookings(
  page = 1,
): Promise<PaginatedResponse<BookingItem>> {
  return apiFetch<PaginatedResponse<BookingItem>>(`/bookings/me?page=${page}`);
}

export async function cancelBooking(bookingId: string): Promise<BookingItem> {
  return apiFetch<BookingItem>(`/bookings/${bookingId}/cancel`, {
    method: "POST",
  });
}
