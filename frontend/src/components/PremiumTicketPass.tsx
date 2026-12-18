import { Printer } from "@phosphor-icons/react";
import { label, money } from "../lib/seats";
import { localDate } from "../lib/program";
import type { BookingItem } from "../lib/api";
export function PremiumTicketPass({
  booking: b,
  action,
}: {
  booking: BookingItem;
  action?: React.ReactNode;
}) {
  const e = b.event;
  return (
    <article className="pass" data-status={b.status}>
      <div className="stub">
        <strong>EVENTRA</strong>
        <span>
          {b.id.startsWith("local-") ? "Demo · " : ""}
          {e.category}
        </span>
        <h3>{e.name}</h3>
        <p>
          {localDate(e.start_datetime)} ·{" "}
          {new Date(e.start_datetime).toLocaleTimeString("en-US", {
            hour: "numeric",
            minute: "2-digit",
          })}
        </p>
        <p>{e.venue}</p>
        <div className="assigned">
          Seats{" "}
          <strong>
            {b.seat_numbers?.length
              ? b.seat_numbers.map((n) => label(n, e.id)).join(", ")
              : b.ticket_quantity + " unnumbered"}
          </strong>
        </div>
      </div>
      <div className="stub-end">
        <strong>{b.status}</strong>
        <code>{b.booking_reference}</code>
        <b>{money(e.id, b.total_price)}</b>
        <div>
          {action}
          <button
            aria-label="Print ticket"
            onClick={(ev) => {
              const ticket = ev.currentTarget.closest("article");
              ticket?.classList.add("print-this");
              window.print();
              ticket?.classList.remove("print-this");
            }}
          >
            <Printer size={20} />
          </button>
        </div>
      </div>
    </article>
  );
}
