import { useState, useRef, useEffect, type CSSProperties } from "react";
import {
  Cube,
  ArrowCounterClockwise,
  Minus,
  Plus,
  Eye,
  ArrowLeft,
  ArrowRight,
  X,
} from "@phosphor-icons/react";
import type { EventItem } from "../lib/api";
import {
  block,
  eclipse,
  label,
  numberOf,
  rowOf,
  sectionOf,
} from "../lib/seats";
import { sections } from "../features/stadium/concert";
import { InteractiveVenue } from "../features/stadium/InteractiveVenue";
import { Poster } from "./EventGrid";
import { cover } from "../lib/art";
import "../features/stadium/stadium.css";
function isMeeting(event: EventItem) {
  return event.total_seats === 10 && /roundtable/i.test(event.name);
}
type Props = {
  event: EventItem;
  section: number;
  selected: number[];
  choose: (n: number) => void;
  unavailable: (n: number) => boolean;
  locked: boolean;
};
export function SeatPicker({
  event,
  section,
  selected,
  choose,
  unavailable,
  locked,
}: Props) {
  const [zoom, setZoom] = useState(1);
  const [turn, rotate] = useState(0);
  const [playing, play] = useState(
    () => !matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [preview, show] = useState(false);
  const [hover, focus] = useState<number>();
  const dialog = useRef<HTMLDialogElement>(null);
  const start = section * block;
  const count = Math.min(block, event.total_seats - start);
  const rows = Math.ceil(count / 10);
  const last = selected.filter((n) => sectionOf(n) === section).at(-1);
  const viewing = last && !unavailable(last) ? last : undefined;
  const viewport = useRef<HTMLDivElement>(null);
  function zoomTo(value: number) {
    setZoom(value);
    requestAnimationFrame(() => {
      const el = viewport.current;
      if (el) el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2;
    });
  }
  return (
    <div className={isMeeting(event) ? "picker meeting" : "picker"}>
      <div className="key">
        <span>Available</span>
        <span>Selected</span>
        <span>Taken</span>
      </div>
      <div className="floor-window" ref={viewport}>
        <div className="floor-size" style={{ width: zoom * 100 + "%" }}>
          <div
            className="map-camera"
            style={
              {
                "--rows": rows,
                "--turn": turn + "deg",
                "--scale": 1 - Math.abs(turn) * 0.011,
              } as CSSProperties
            }
          >
            <div className="auditorium">
              {isMeeting(event) ? (
                <div className="meeting-table">
                  <span>Table A</span>
                </div>
              ) : (
                <div className="proscenium">
                  <div>
                    <Poster event={event} />
                  </div>
                  <strong>STAGE</strong>
                </div>
              )}
              {Array.from({ length: rows }, (_, r) => (
                <div
                  className="bench"
                  key={r}
                  style={{ "--r": r } as CSSProperties}
                >
                  <span>{rowOf(start + 10 * r + 1)}</span>
                  {Array.from({ length: 10 }, (_, c) => {
                    const n = start + 10 * r + c + 1;
                    const offset = c - 4.5;
                    return n > start + count ? (
                      <i key={n} />
                    ) : (
                      <button
                        key={n}
                        className="chair"
                        style={
                          {
                            "--arc": -offset * offset * 0.145 + "cqw",
                            "--yaw": -offset * 2 + "deg",
                          } as CSSProperties
                        }
                        disabled={locked || unavailable(n)}
                        aria-label={"Row " + rowOf(n) + ", seat " + numberOf(n)}
                        aria-pressed={selected.includes(n) && !unavailable(n)}
                        onMouseEnter={() => focus(n)}
                        onMouseLeave={() => focus(undefined)}
                        onFocus={() => focus(n)}
                        onBlur={() => focus(undefined)}
                        onClick={() => choose(n)}
                      >
                        <i />
                        <b>{numberOf(n)}</b>
                      </button>
                    );
                  })}
                  <span>{rowOf(start + 10 * r + 1)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
      <div className="map-tools">
        <span>
          <Cube weight="duotone" />
          {hover
            ? label(hover, event.id) + (unavailable(hover) ? " · Taken" : "")
            : "3D view"}
        </span>
        <div>
          <button
            aria-label="Rotate left"
            title="Rotate left"
            disabled={turn <= -12}
            onClick={() => rotate(turn - 6)}
          >
            <ArrowLeft />
          </button>
          <button
            aria-label="Rotate right"
            title="Rotate right"
            disabled={turn >= 12}
            onClick={() => rotate(turn + 6)}
          >
            <ArrowRight />
          </button>
          <button
            aria-label="Zoom out"
            disabled={zoom === 1}
            onClick={() => zoomTo(zoom - 0.25)}
          >
            <Minus />
          </button>
          <button
            aria-label="Zoom in"
            disabled={zoom === 1.75}
            onClick={() => zoomTo(zoom + 0.25)}
          >
            <Plus />
          </button>
          <button
            aria-label="Reset view"
            title="Reset view"
            onClick={() => {
              rotate(0);
              zoomTo(1);
            }}
          >
            <ArrowCounterClockwise />
          </button>
        </div>
      </div>
      <div className="preview-row">
        {viewing ? (
          <button
            onClick={() => {
              show(true);
              dialog.current?.showModal();
            }}
          >
            <Eye size={20} />
            View from {label(viewing, event.id)} <ArrowRight />
          </button>
        ) : (
          <span>Select a seat to preview the view.</span>
        )}
      </div>
      <dialog
        className="sight-dialog"
        ref={dialog}
        onClose={() => show(false)}
        aria-label="Seat preview"
      >
        <div className="map-head">
          <strong>
            {viewing ? label(viewing, event.id) : "Seat unavailable"} ·
            Illustrative view
          </strong>
          <button
            aria-label="Close preview"
            onClick={() => dialog.current?.close()}
          >
            <X size={24} />
          </button>
        </div>
        {preview &&
          viewing &&
          (event.id === eclipse ? (
            <div className="arena mini">
              <InteractiveVenue
                playing={playing}
                toggleShow={() => play(!playing)}
                section={sections[section]}
                seat={viewing - start - 1}
              />
            </div>
          ) : (
            <AuditoriumView
              event={event}
              seat={viewing - start - 1}
              count={count}
            />
          ))}
      </dialog>
    </div>
  );
}
function AuditoriumView({
  event,
  seat,
  count,
}: {
  event: EventItem;
  seat: number;
  count: number;
}) {
  const fallback = cover(event);
  const table = isMeeting(event);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [failed, fail] = useState(false);
  const [pan, look] = useState(0);
  const camera = useRef<((angle: number) => void) | null>(null);
  useEffect(() => {
    const node = canvas.current;
    const lost = () => fail(true);
    node?.addEventListener("webglcontextlost", lost);
    let active = true;
    let cleanup: (() => void) | undefined;
    import("../features/auditorium")
      .then(({ renderHouse }) => {
        if (active && canvas.current) {
          const engine = renderHouse(
            canvas.current,
            seat,
            count,
            event.image_url || fallback,
            fallback,
            table,
          );
          camera.current = engine.look;
          cleanup = engine.dispose;
        }
      })
      .catch(() => {
        if (active) fail(true);
      });
    return () => {
      active = false;
      node?.removeEventListener("webglcontextlost", lost);
      cleanup?.();
      camera.current = null;
    };
  }, [fallback, event.image_url, seat, count, table]);
  function move(n: number) {
    look(n);
    camera.current?.(n);
  }
  return (
    <div className="house">
      {failed ? (
        <>
          <Poster event={event} />
          <span>Event photo · 3D rendering unavailable</span>
        </>
      ) : (
        <>
          <canvas aria-label="View from your seat" ref={canvas} />
          <div>
            <button
              aria-label="Look left"
              disabled={pan <= -3}
              onClick={() => move(pan - 1)}
            >
              <ArrowLeft />
            </button>
            Look around
            <button
              aria-label="Look right"
              disabled={pan >= 3}
              onClick={() => move(pan + 1)}
            >
              <ArrowRight />
            </button>
          </div>
        </>
      )}
    </div>
  );
}
