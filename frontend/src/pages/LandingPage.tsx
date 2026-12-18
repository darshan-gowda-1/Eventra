import { useEffect, useState } from "react";
import { cover } from "../lib/art";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  ArrowLeft,
  CalendarBlank,
  MapPin,
  Ticket,
  Cube,
  Pause,
  Play,
  Waveform,
} from "@phosphor-icons/react";
import { EventGrid } from "../components/EventGrid";
import { ShowLights } from "../components/ShowLights";
import { localDate, useProgram } from "../lib/program";
import { CURATED_EVENTS } from "../lib/catalog";

export function LandingPage() {
  const [index, setIndex] = useState(0);
  const { items, loading, query, demo } = useProgram();
  const [running, setRunning] = useState(
    () => !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const change = () => setRunning(!media.matches);
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, []);
  const picks = demo
    ? [CURATED_EVENTS[3], CURATED_EVENTS[2]].filter((item) =>
        items.includes(item),
      )
    : items.slice(0, 2);
  const count = picks.length + 1;
  const n = index % count;
  const event = picks[n - 1];
  const words = event?.name.split(" ") ?? [];
  const split = Math.ceil(words.length / 2);
  const lines = event
    ? [words.slice(0, split).join(" "), words.slice(split).join(" ")]
    : ["Eclipse", "World Tour"];
  return (
    <>
      <section
        aria-label="Featured events"
        className={"feature " + (running ? "" : "still")}
      >
        <div className="stage-art" key={event?.id ?? "tour"}>
          <img
            alt=""
            fetchPriority="high"
            src={event ? event.image_url || cover(event) : "/eclipse.webp"}
            onError={(e) => {
              if (event) e.currentTarget.src = cover(event);
            }}
          />
          {!event && <ShowLights running={running} />}
        </div>
        <div className="wrap feature-body">
          <div className="date-stamp" aria-hidden="true">
            <b>{event ? new Date(event.start_datetime).getDate() : "20"}</b>
            <span>
              {event
                ? new Date(event.start_datetime).toLocaleString("en-US", {
                    month: "short",
                  })
                : "Nov"}
            </span>
          </div>
          <div key={n} className="feature-copy" aria-live="polite">
            <div className="tagline">
              <Waveform size={23} weight="bold" /> In the spotlight <i />
              {event?.category ?? "Live concert"}
            </div>
            <h1 className={event ? "alternate" : ""}>
              <span>{lines[0]}</span> <span>{lines[1]}</span>
            </h1>
            <div className="event-meta">
              <span>
                <CalendarBlank />
                {event ? localDate(event.start_datetime) : "Sat, 20 Nov 2027"}
                <b>·</b>
                {event
                  ? new Date(event.start_datetime).toLocaleTimeString("en-US", {
                      hour: "numeric",
                      minute: "2-digit",
                    })
                  : "7:00 PM"}
              </span>
              <span>
                <MapPin />
                {event?.venue ?? "DY Patil Stadium, Mumbai"}
              </span>
            </div>
            <div className="actions">
              <Link
                to={event ? "/events/" + event.id : "/stadium"}
                className="cta"
              >
                <Ticket weight="fill" />
                {event ? "View event" : "Select seats"}
                <ArrowRight weight="bold" />
              </Link>
              {!event && (
                <Link to="/stadium?tour=1" className="ghost">
                  <Cube />
                  3D preview
                </Link>
              )}
            </div>
          </div>
          <div className="feature-base">
            {count > 1 && (
              <div className="switcher">
                <button
                  aria-label="Previous feature"
                  onClick={() => setIndex((n + count - 1) % count)}
                >
                  <ArrowLeft />
                </button>
                <button
                  aria-label="Next feature"
                  onClick={() => setIndex((n + 1) % count)}
                >
                  <ArrowRight />
                </button>
                <span>0{n + 1}</span>
                <div className="progress">
                  <div
                    style={{
                      width: 100 / count + "%",
                      transform: "translateX(" + n * 100 + "%)",
                    }}
                  />
                </div>
                0{count}
              </div>
            )}
            {!event && (
              <button
                className="motion-key"
                aria-label={running ? "Pause motion" : "Play motion"}
                onClick={() => setRunning(!running)}
              >
                {running ? <Pause weight="fill" /> : <Play weight="fill" />}
              </button>
            )}
          </div>
        </div>
      </section>
      <div className="season">
        <section className="wrap upcoming">
          <div className="list-head">
            <h2>Upcoming events</h2>
            <Link to="/events">
              View all <ArrowRight weight="bold" />
            </Link>
          </div>
          {query.isError ? (
            <button className="cta" onClick={() => query.refetch()}>
              Couldn’t load events. Retry
            </button>
          ) : (
            <EventGrid
              loading={loading}
              events={
                demo
                  ? [
                      CURATED_EVENTS[0],
                      CURATED_EVENTS[1],
                      CURATED_EVENTS[6],
                      CURATED_EVENTS[3],
                    ].filter((e) => items.includes(e))
                  : items.slice(0, 4)
              }
            />
          )}
          {demo && !loading && (
            <p className="demo-note">
              Previewing the demo catalog. <Link to="/login">Sign in</Link> for
              account reservations.
            </p>
          )}
        </section>
      </div>
    </>
  );
}
