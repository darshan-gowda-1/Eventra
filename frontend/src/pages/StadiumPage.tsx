import { useEffect, useState, type CSSProperties } from "react";
import { Brand } from "../components/Navbar";
import { Link, useSearchParams, useNavigate } from "react-router-dom";
import {
  Cube,
  Ticket,
  UserCircle,
  CalendarBlank,
  MapPin,
  ArrowRight,
  Plus,
  Minus,
  ArrowsOut,
  ArrowsIn,
  CaretRight,
  MusicNotes,
  Stack,
  CursorClick,
} from "@phosphor-icons/react";
import { InteractiveVenue } from "../features/stadium/InteractiveVenue";
import "../features/stadium/stadium.css";

import { tiers, sections } from "../features/stadium/concert";
const tint = (index: number) =>
  ({ "--tone": tiers[index].color }) as CSSProperties;
export function StadiumPage({ signedIn }: { signedIn: boolean }) {
  const [search, change] = useSearchParams();
  const tour = search.get("tour") === "1";
  function setTour(enabled: boolean) {
    change(enabled ? { tour: "1" } : {}, { replace: true });
    setZoom(1);
    setExpanded(false);
  }
  const [playing, setPlaying] = useState(
    () => !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const change = () => setPlaying(!media.matches);
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, []);
  const playback = { playing, toggleShow: () => setPlaying((value) => !value) };
  const navigate = useNavigate();
  const [filter, setFilter] = useState<number>();
  const [zoom, setZoom] = useState(1);
  const [expanded, setExpanded] = useState(false);
  function enterSection(zone: (typeof sections)[number]) {
    navigate(
      "/events/curated-eclipse?section=" +
        (sections.findIndex((s) => s.name === zone.name) + 1),
    );
  }
  return (
    <div
      className={
        "arena " + (tour ? "touring " : "") + (expanded ? "expanded" : "")
      }
      style={tint(1)}
    >
      <header>
        <Brand />
        {tour ? (
          <div className="tour-label">
            <Cube size={20} />
            3D venue preview
          </div>
        ) : (
          <ol>
            {["Section", "Seat", "Confirm"].map((name, i) => (
              <li
                key={name}
                className={i === 0 ? "active" : ""}
                aria-current={i === 0 ? "step" : undefined}
              >
                <b>{i + 1}</b>
                {name}
              </li>
            ))}
          </ol>
        )}
        <nav>
          <Link to="/events">Explore events</Link>
          <Link
            aria-label={signedIn ? "My bookings" : "Sign in"}
            to={signedIn ? "/bookings" : "/login"}
          >
            {signedIn ? <Ticket size={22} /> : <UserCircle size={22} />}
            <span>{signedIn ? "My bookings" : "Sign in"}</span>
          </Link>
        </nav>
      </header>
      <main>
        <div className="overview">
          <InteractiveVenue
            {...playback}
            zoom={zoom}
            tour={tour}
            choose={enterSection}
          />
          <div className="concert">
            <small>
              <MusicNotes weight="fill" /> CONCERT PREVIEW
            </small>
            <h1>Eclipse World Tour</h1>
            <div>
              <span>
                <CalendarBlank /> Sat, 20 Nov 2027 · 7:00 PM
              </span>
              <span>
                <MapPin /> DY Patil Stadium, Mumbai
              </span>
            </div>
          </div>
          {!tour && (
            <div className="tools">
              <button
                aria-label={expanded ? "Exit expanded view" : "Expand view"}
                onClick={() => setExpanded(!expanded)}
              >
                {expanded ? <ArrowsIn /> : <ArrowsOut />}
              </button>
              <button
                aria-label="Zoom in"
                disabled={zoom >= 1.2}
                onClick={() => setZoom(1.2)}
              >
                <Plus />
              </button>
              <button
                aria-label="Zoom out"
                disabled={zoom === 1}
                onClick={() => setZoom(1)}
              >
                <Minus />
              </button>
            </div>
          )}
          {!tour &&
            sections.map((s) => (
              <button
                key={s.name}
                className={
                  "pin " +
                  (filter !== undefined && filter !== s.tier ? "dim" : "")
                }
                style={{
                  ...tint(s.tier),
                  left:
                    "clamp(min(13%,85px), " +
                    (50 + (s.x - 50) * zoom) +
                    "%, max(87%,100% - 85px))",
                  top: 50 + (s.y - 50) * zoom + "%",
                }}
                onClick={() => enterSection(s)}
              >
                <i />
                {s.name}
                <CaretRight weight="bold" />
              </button>
            ))}
        </div>
      </main>
      {tour && (
        <footer className="tour-bar">
          <div>
            <strong>Eclipse World Tour</strong>
            <span>Simulated concert · No live reservations</span>
          </div>
          <button className="cta" onClick={() => setTour(false)}>
            Choose section <ArrowRight />
          </button>
        </footer>
      )}
      {!tour && (
        <footer>
          <button
            className="tour-btn"
            aria-label="3D preview"
            onClick={() => setTour(true)}
          >
            <Cube size={20} />
            3D preview
          </button>
          <div className="instruction">
            <CursorClick size={28} />
            <div>
              Select a section<span>Choose a zone to see seats</span>
            </div>
          </div>
          <div className="tiers">
            {tiers.map((t, i) => (
              <button
                key={i}
                style={tint(i)}
                aria-label={"Highlight " + t.name + " " + t.price}
                aria-pressed={filter === i}
                onClick={() => setFilter(filter === i ? undefined : i)}
              >
                <Stack weight="duotone" />
                <div>
                  {t.name}
                  <strong>{t.price}</strong>
                </div>
              </button>
            ))}
          </div>
        </footer>
      )}
    </div>
  );
}
