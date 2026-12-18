import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { sections, tiers, takenSeats } from "./concert";
import { block, vector, position } from "./layout";

// Batch the repeated chair and stage parts by surface finish.
function batch(
  scene: T.Scene,
  geometry: T.BufferGeometry,
  material: T.Material,
) {
  const matrices: T.Matrix4[] = [],
    colors: T.Color[] = [];
  const helper = new T.Object3D();
  return {
    add(
      color: T.ColorRepresentation,
      x: number,
      y: number,
      z: number,
      w: number,
      h: number,
      d: number,
      yaw = 0,
      tilt = 0,
      roll = 0,
    ) {
      helper.position.set(x, y, z);
      helper.scale.set(w, h, d);
      helper.rotation.set(tilt, yaw, roll, "YXZ");
      helper.updateMatrix();
      matrices.push(helper.matrix.clone());
      colors.push(new T.Color(color));
    },
    finish() {
      const items = new T.InstancedMesh(geometry, material, matrices.length);
      matrices.forEach((m, i) => {
        items.setMatrixAt(i, m);
        items.setColorAt(i, colors[i]);
      });
      scene.add(items);
    },
  };
}

export function installFittings(scene: T.Scene, compact = false) {
  const steel = batch(
    scene,
    new T.BoxGeometry(),
    compact
      ? new T.MeshLambertMaterial()
      : new T.MeshStandardMaterial({ metalness: 0.42, roughness: 0.52 }),
  );
  const trim = batch(scene, new T.BoxGeometry(), new T.MeshBasicMaterial());
  const fabric = batch(
    scene,
    compact ? new T.BoxGeometry() : new RoundedBoxGeometry(1, 1, 1, 1, 0.16),
    compact
      ? new T.MeshLambertMaterial()
      : new T.MeshStandardMaterial({ roughness: 0.72 }),
  );
  const targets: T.Mesh[] = [];
  const up = vector(0, 1, 0);
  const black = 0x151327;
  for (const s of sections) {
    const { center, angle, rise } = block(s);
    const tint = tiers[s.tier].color;
    function local(x: number, y: number, z: number) {
      return vector(x, y, z).applyAxisAngle(up, angle).add(center).toArray();
    }
    for (let row = 0; row < 8; row++) {
      const y = (row - 3.5) * rise,
        z = (row - 3.5) * 1.1;
      const height = center.y + y + 0.12;
      steel.add(
        0x29263c,
        ...local(0, y - height / 2, z),
        10,
        height,
        1.1,
        angle,
      );
      for (const side of [-1, 1]) {
        trim.add(
          tint,
          ...local(side * 4.94, y + 0.018, z),
          0.05,
          0.045,
          1.1,
          angle,
        );
        if (s.tier >= 2) {
          steel.add(
            0x59566a,
            ...local(side * 4.96, y + 0.4, z),
            0.036,
            0.8,
            0.036,
            angle,
          );
          steel.add(
            0x7c7c8c,
            ...local(side * 4.96, y + 0.8, z),
            0.05,
            0.05,
            1.25,
            angle,
            -Math.atan(rise / 1.1),
          );
        }
      }
      if (row === 0 || row === 7) {
        const edge = z + (row === 0 ? -1 : 1) * 0.55;
        trim.add(tint, ...local(0, y, edge), 10, 0.06, 0.05, angle);
        if (height > 2)
          for (let level = 1; level < height; level += 1.2) {
            steel.add(
              0x43364c,
              ...local(0, y - level, edge),
              10,
              0.14,
              0.12,
              angle,
            );
            trim.add(
              new T.Color(tint).multiplyScalar(0.27),
              ...local(0, y - level + 0.06, edge),
              10,
              0.035,
              0.15,
              angle,
            );
          }
      }
    }
    const hit = new T.Mesh(
      new T.BoxGeometry(10, 0.12, 9),
      new T.MeshBasicMaterial(),
    );
    hit.position.copy(center);
    hit.position.y += 0.66;
    hit.rotation.set(-Math.atan(rise / 1.1), angle, 0, "YXZ");
    hit.visible = false;
    hit.userData.section = s;
    scene.add(hit);
    targets.push(hit);
    for (let n = 0; n < 80; n++) {
      const p = position(s, n);
      const cloth = new T.Color(takenSeats.has(n) ? "#3b394c" : tint);
      function seat(x: number, y: number, z: number) {
        return vector(x, y, z).applyAxisAngle(up, angle).add(p).toArray();
      }
      steel.add(black, ...seat(0, 0.17, 0), 0.16, 0.34, 0.25, angle);
      trim.add(0x090719, ...seat(0, 0.015, 0), 0.77, 0.02, 0.74, angle);
      for (const side of [-1, 1]) {
        steel.add(
          0x302e41,
          ...seat(side * 0.366, 0.44, 0.12),
          0.045,
          0.32,
          0.06,
          angle,
        );
        steel.add(
          0x302e41,
          ...seat(side * 0.366, 0.59, 0.02),
          0.074,
          0.057,
          0.45,
          angle,
        );
      }
      fabric.add(cloth, ...seat(0, 0.352, 0), 0.69, 0.15, 0.59, angle);
      fabric.add(
        cloth,
        ...seat(0, 0.692, 0.31),
        0.708,
        0.698,
        0.115,
        angle,
        0.154,
      );
      trim.add(cloth, ...seat(0, 1.02, 0.42), 0.54, 0.023, 0.012, angle, 0.15);
      steel.add(
        0x201935,
        ...seat(0, 0.69, 0.38),
        0.58,
        0.49,
        0.04,
        angle,
        0.154,
      );
      trim.add(
        new T.Color(cloth).multiplyScalar(0.68),
        ...seat(0, 0.849, 0.435),
        0.41,
        0.031,
        0.012,
        angle,
        0.154,
      );
    }
  }
  // Raised deck, fascia strips, stairs and the overhead lighting truss.
  steel.add(black, 0, 0.68, -13, 30, 1.55, 5.1);
  for (let i = 0; i < 3; i++)
    trim.add(
      i === 0 ? 0xffddb1 : 0xd92686,
      0,
      1.44 - i * 0.17,
      -10.44,
      30,
      0.045,
      0.06,
    );
  for (let i = 0; i < 12; i++) {
    steel.add(
      0x202034,
      (i - 5.5) * 2.45,
      1.51,
      -10.83,
      0.87,
      0.32,
      0.45,
      0,
      -0.32,
    );
  }
  for (let i = 0; i < 60; i++) {
    const x = (i - 29.5) * 0.51;
    steel.add(
      0x786b84,
      x,
      9.92,
      -13.18,
      0.052,
      0.72,
      0.06,
      0,
      0,
      i % 2 ? 0.78 : -0.78,
    );
    trim.add(
      i % 3 === 0 ? 0xff5ca8 : 0x78baff,
      x,
      9.66,
      -13.1,
      0.18,
      0.06,
      0.06,
    );
  }
  for (const y of [9.65, 10.18])
    steel.add(0x787381, 0, y, -13.16, 30.9, 0.06, 0.08);
  for (const side of [-1, 1]) {
    for (let j = 0; j < 8; j++) {
      steel.add(
        black,
        side * 9.59,
        9.13 - j * 0.54,
        -12.28,
        0.89,
        0.51,
        0.76,
        0,
        0.04 * j,
      );
      steel.add(
        0x333141,
        side * 9.59,
        9.13 - j * 0.54,
        -11.92,
        0.84,
        0.45,
        0.06,
        0,
        0.04 * j,
      );
    }
    for (let j = 0; j < 14; j++) {
      const y = 1.7 + j * 0.62;
      steel.add(
        0x918299,
        side * 15,
        y,
        -11.7,
        0.06,
        0.89,
        0.06,
        0,
        0,
        j % 2 ? 0.8 : -0.8,
      );
      trim.add(
        j % 2 ? 0xac5aff : 0xff3eaa,
        side * 15.4,
        y,
        -11.7,
        0.08,
        0.54,
        0.085,
      );
    }
    for (const x of [14.7, 15.3])
      steel.add(0x777483, x * side, 5.65, -11.7, 0.08, 9.3, 0.08);
    for (let j = 0; j < 10; j++) {
      const y = 1.41 - j * 0.152,
        z = -10.16 + j * 0.32;
      steel.add(0x29243a, side * 7.7, y - 0.08, z, 3.4, 0.16, 0.32);
      trim.add(0xff8aa4, side * 7.7, y, z + 0.16, 3.38, 0.018, 0.02);
    }
    for (let i = 0; i < 30; i++) {
      const a = ((i + 0.5) * Math.PI) / 30;
      steel.add(
        black,
        side * Math.sin(a) * 27.75,
        0.115,
        Math.cos(a) * 27.75,
        2.9,
        0.42,
        0.25,
        a * side,
      );
      trim.add(
        0x8b59ff,
        side * Math.sin(a) * 27.75,
        0.33,
        Math.cos(a) * 27.75,
        2.9,
        0.045,
        0.25,
        a * side,
      );
    }
  }
  // Silhouette behind the mixing desk, lit from the stage screen.
  steel.add(black, 0, 2.01, -11.53, 4.5, 1.1, 0.96);
  trim.add(0xff53a4, 0, 2.56, -11.05, 4.5, 0.026, 0.03);
  const silhouette = batch(
    scene,
    new T.SphereGeometry(1, 14, 10),
    new T.MeshStandardMaterial({ color: 0x1a1320, roughness: 0.79 }),
  );
  silhouette.add(0xffffff, 0, 3.21, -11.96, 0.143, 0.182, 0.155);
  silhouette.add(0xffffff, 0, 2.8, -11.96, 0.268, 0.38, 0.16);
  for (const side of [-1, 1]) {
    silhouette.add(0xffffff, side * 0.14, 3.2, -11.96, 0.043, 0.078, 0.075);
    silhouette.add(
      0xffffff,
      side * 0.26,
      2.83,
      -11.9,
      0.083,
      0.208,
      0.089,
      0,
      -0.35,
      side * 0.54,
    );
    silhouette.add(
      0xffffff,
      side * 0.36,
      2.66,
      -11.73,
      0.069,
      0.185,
      0.07,
      0,
      -0.99,
      side * 0.12,
    );
    steel.add(0x363342, side * 0.47, 2.59, -11.61, 0.4, 0.075, 0.42);
    trim.add(0xffc564, side * 0.47, 2.63, -11.5, 0.29, 0.012, 0.033);
  }
  silhouette.finish();
  steel.finish();
  trim.finish();
  fabric.finish();
  const key = new T.DirectionalLight(0xffe1fb, 2);
  key.position.set(-3, 9, 2);
  const rim = new T.DirectionalLight(0x958aff, 2.45);
  rim.position.set(3, 4, -9);
  const glow = new T.PointLight(0xff438a, 180, 27, 1.55);
  glow.position.set(0, 6, -9);
  scene.add(key, rim, glow, new T.HemisphereLight(0xe5ddff, 0x9249ff, 0.96));
  return { targets, glow };
}
