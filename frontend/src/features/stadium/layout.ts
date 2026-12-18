import { Vector3 } from "three";
import type { Zone } from "./venue";
export const vector = (x: number, y: number, z: number) => new Vector3(x, y, z);
export const stage = vector(0, 5, -13);
export function block(s: Zone) {
  const direction = Math.sign(s.x - 50);
  const center = vector(
    direction * [0, 5.7, 14.5, 22][s.tier],
    [0.1, 0.45, 2.5, 7][s.tier],
    [-4, 7, 4, 1][s.tier],
  );
  const angle = direction * [0, 0, 0.78, 1.03][s.tier];
  return { center, angle, rise: [0.025, 0.08, 0.4, 0.52][s.tier] };
}
export function position(s: Zone, id: number) {
  const { center, angle, rise } = block(s);
  const back = Math.floor(id / 10) - 3.5;
  return vector(((id % 10) - 4.5) * 0.93, back * rise, back * 1.1)
    .applyAxisAngle(vector(0, 1, 0), angle)
    .add(center);
}
