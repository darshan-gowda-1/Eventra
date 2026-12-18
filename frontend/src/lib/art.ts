import type { BookingEventSummary } from "./api";

const artwork: Record<string, string> = {
  "TECH-CONF-2027": "/event-poster-summit.webp",
  "LAST-SEAT-2027": "/event-poster-design.webp",
  "JAZZ-NIGHT-2027": "/event-poster-jazz.webp",
  "DESIGN-LAB-2027": "/event-poster-ai.webp",
  "CRAFT-SUMMIT-2026": "/event-poster-summit.webp",
  "INDIE-NIGHTS-BLR": "/event-poster-music.webp",
  "DESIGN-SYSTEMS-WORKSHOP": "/event-poster-ai.webp",
  "OPEN-SOURCE-DAY-2026": "/event-poster-design.webp",
  "SYNTH-ARENA-SOLD-OUT": "/eclipse.webp",
  "ECLIPSE-2027": "/eclipse.webp",
};
type Printable = Pick<BookingEventSummary, "event_code" | "name">;
export function cover(event: Printable) {
  const known = artwork[event.event_code];
  if (known) return known;
  // An original screen-printed spiral for events with no supplied photo.
  const seed = Array.from(event.event_code + event.name).reduce(
    (hash, c) => (hash * 31 + c.charCodeAt(0)) >>> 0,
    0,
  );
  const hue = seed % 360;
  const lines = Array.from(
    { length: 65 },
    (_, n) =>
      '<ellipse cx="400" cy="225" rx="' +
      (70 + n * 5) +
      '" ry="' +
      (30 + n * 2) +
      '" transform="rotate(' +
      ((seed % 90) + n * (2 + (seed % 7))) +
      ' 400 225)"/>',
  ).join("");
  return (
    "data:image/svg+xml;charset=utf-8," +
    encodeURIComponent(
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450"><rect width="800" height="450" fill="hsl(' +
        hue +
        ',60%,16%)"/><g stroke="hsl(' +
        ((hue + 70) % 360) +
        ',90%,72%)" stroke-width="3" fill="none">' +
        lines +
        "</g></svg>",
    )
  );
}
