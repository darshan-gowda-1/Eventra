import { useState, useEffect, useRef } from "react";
import { CaretLeft, CaretRight, Play, Pause } from "@phosphor-icons/react";
import type { Zone, buildVenue } from "./venue";
import { SeatView } from "./SeatView";
type Props = {
  playing: boolean;
  tour?: boolean;
  toggleShow: () => void;
  section?: Zone;
  seat?: number;
  zoom?: number;
  choose?: (zone: Zone) => void;
};
export function InteractiveVenue({
  playing,
  toggleShow,
  tour,
  section,
  seat,
  zoom = 1,
  choose,
}: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const engine = useRef<ReturnType<typeof buildVenue> | null>(null);
  const [pan, setPan] = useState(0);
  const [failed, setFailed] = useState(false);
  const [ready, setReady] = useState(false);
  const handler = useRef(choose);
  useEffect(() => {
    handler.current = choose;
  }, [choose]);
  useEffect(() => {
    let active = true;
    const element = ref.current;
    function lost() {
      if (active) {
        setFailed(true);
        engine.current?.dispose();
        engine.current = null;
      }
    }
    element?.addEventListener("webglcontextlost", lost);
    import("./venue")
      .then(({ buildVenue }) => {
        if (!active || !ref.current) return;
        engine.current = buildVenue(ref.current, (s) => handler.current?.(s));
        setReady(true);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
      element?.removeEventListener("webglcontextlost", lost);
      engine.current?.dispose();
      engine.current = null;
    };
  }, []);
  useEffect(() => {
    if (ready)
      engine.current?.update({ section, seat, zoom, pan, playing, tour });
  }, [section, seat, zoom, pan, ready, playing, tour]);
  if (failed)
    return section && seat !== undefined ? (
      <SeatView
        x={section.x}
        tier={section.tier}
        row={Math.floor(seat / 10)}
        number={(seat % 10) + 1}
      />
    ) : (
      <>
        <div
          className="panorama"
          style={{ transform: "scale(" + zoom + ")" }}
        />
        <span className="fallback-note">Static view · WebGL unavailable</span>
      </>
    );
  const limit = section ? 1 : 0.36;
  const controls = (
    <div className="orbit">
      <button
        className="show-toggle"
        aria-label={playing ? "Pause show" : "Play show"}
        title={playing ? "Pause show" : "Play show"}
        onClick={toggleShow}
      >
        {playing ? <Pause weight="fill" /> : <Play weight="fill" />}
      </button>
      <button
        aria-label={section ? "Look left" : "Rotate left"}
        disabled={pan >= limit}
        onClick={() => setPan(Math.min(limit, pan + 0.18))}
      >
        <CaretLeft />
      </button>
      <span>
        {section
          ? "Drag to look around"
          : tour
            ? "Pan camera"
            : "Drag to rotate · 3D"}
      </span>
      <button
        aria-label={section ? "Look right" : "Rotate right"}
        disabled={pan <= -limit}
        onClick={() => setPan(Math.max(-limit, pan - 0.18))}
      >
        <CaretRight />
      </button>
    </div>
  );
  const view = (
    <>
      {!ready && <div className="panorama" />}
      <canvas
        style={{ opacity: ready ? 1 : 0 }}
        ref={ref}
        className="venue"
        aria-label={section ? "View from your seat" : "3D concert stadium"}
      />
      {ready && controls}
    </>
  );
  return section ? <div className="from-seat">{view}</div> : view;
}
