import { useState } from "react";
import { CaretLeft, CaretRight } from "@phosphor-icons/react";

export function SeatView({
  x,
  tier,
  row,
  number,
}: {
  x: number;
  tier: number;
  row: number;
  number: number;
}) {
  const [pan, setPan] = useState(0);
  const side = (x - 50) * 12 + (number - 5.5) * 6;
  const depth = [325, 510, 495, 655][tier] + row * 13;
  const height = [19, 32, 115, 210][tier] + row * (tier < 2 ? 1 : 5);
  const yaw = Math.atan2(side, depth);
  const pitch = -Math.atan2(height - 73, Math.hypot(side, depth));
  return (
    <div className="sight" role="region" aria-label="View from your seat">
      <div
        className="world"
        style={{
          transform: `translateZ(var(--lens)) rotateX(${pitch}rad) rotateY(${pan - yaw}rad) translate3d(${-side}px,${height}px,${-depth}px)`,
        }}
      >
        <div className="screen" />
        <div className="ground" />
        {[-1, 1].map((sign) => (
          <div
            key={sign}
            className="stands"
            style={{
              transform: `translateX(${sign * 565}px) rotateY(${sign * -90}deg)`,
            }}
          />
        ))}
        <div className="runway" />
      </div>
      <button
        aria-label="Look left"
        disabled={pan >= 0.3}
        onClick={() => setPan(pan + 0.15)}
      >
        <CaretLeft />
      </button>
      <button
        aria-label="Look right"
        disabled={pan <= -0.3}
        onClick={() => setPan(pan - 0.15)}
      >
        <CaretRight />
      </button>
      <span>Simulated 3D view</span>
    </div>
  );
}
