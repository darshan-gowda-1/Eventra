import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
// A raked ten-wide auditorium. One world unit is approximately one metre.
export function renderHouse(
  canvas: HTMLCanvasElement,
  seat: number,
  count: number,
  image: string,
  fallback: string,
  table: boolean,
) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true });
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(64, 1, 0.05, 60);
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio));
  scene.background = new T.Color(0x080912);
  scene.add(new T.HemisphereLight(0xcad8ff, 0x241536, 1.4));
  const light = new T.PointLight(0xfedab1, 85, 18);
  light.position.set(0, 4, -2);
  scene.add(light);
  const rim = new T.PointLight(0x908fff, 68, 16);
  rim.position.set(0, 4, 5);
  scene.add(rim);
  const materials = new Map<number, T.Material>();
  const meshes = new Map<
    string,
    { geo: T.BufferGeometry; mat: T.Material; matrices: T.Matrix4[] }
  >();
  function box(
    x: number,
    y: number,
    z: number,
    w: number,
    h: number,
    d: number,
    color: number,
    r = 0,
    tilt = 0,
    yaw = 0,
    lit = false,
  ) {
    const key = [w, h, d, color, r, lit].join("/");
    if (!materials.has(color))
      materials.set(
        color,
        lit
          ? new T.MeshBasicMaterial({ color })
          : new T.MeshStandardMaterial({ color, roughness: 0.65 }),
      );
    if (!meshes.has(key))
      meshes.set(key, {
        geo: r
          ? new RoundedBoxGeometry(w, h, d, 3, r)
          : new T.BoxGeometry(w, h, d),
        mat: materials.get(color)!,
        matrices: [],
      });
    const matrix = new T.Matrix4().makeRotationFromEuler(
      new T.Euler(tilt, yaw, 0),
    );
    matrix.setPosition(x, y, z);
    meshes.get(key)!.matrices.push(matrix);
  }
  box(0, -0.18, 2, 20, 0.32, 26, 0x171626);
  box(0, 0.35, -5, 11, 0.7, 3.8, 0x31202b, 0.08);
  box(0, 0.68, -3.08, 11, 0.033, 0.04, 0xffdc98, 0, 0, 0, true);
  box(0, 3.5, -7, 19, 8, 0.2, 0x251c32);
  box(0, 7, 0, 21, 0.24, 22, 0x0b0b18);
  for (const side of [-1, 1]) {
    box(side * 6.1, 3, 0, 0.2, 8, 24, 0x261731);
    for (let i = 0; i < 22; i++) {
      box(side * 5.96, 3, i * 0.72 - 6, 0.15, 7, 0.46, 0x522e35, 0.06);
      box(
        side * 5.85,
        3,
        i * 0.72 - 6,
        0.03,
        4,
        0.026,
        0xfca16b,
        0,
        0,
        0,
        true,
      );
    }
    for (let i = 0; i < 16; i++)
      box(side * (4.2 + i * 0.125), 3, -5.8, 0.12, 7, 0.28, 0x4c2742, 0.05);
    for (let i = 0; i < 8; i++)
      box(
        side * (i + 0.5) * 0.66,
        5.6,
        -5,
        0.33,
        0.1,
        0.25,
        0xffefd8,
        0,
        0,
        0,
        true,
      );
  }
  if (table) {
    box(0, 0.73, 0, 4.68, 0.095, 1.65, 0x995d35, 0.04);
    for (const side of [-1, 1]) {
      box(side * 1.75, 0.34, 0, 0.12, 0.68, 1.05, 0x281e17);
      box(0, 2.5, side * 5.9, 12, 0.01, 0.06, 0xffcf83, 0, 0, 0, true);
      for (let index = -2; index <= 2; index++) {
        box(index * 0.9, 0.79, side * 0.48, 0.28, 0.012, 0.36, 0xebe0cf);
        box(index * 0.9 + 0.17, 0.8, side * 0.48, 0.018, 0.019, 0.24, 0x121211);
        box(
          index * 0.9 - 0.24,
          0.85,
          side * 0.39,
          0.09,
          0.14,
          0.09,
          0xdbc4b0,
          0.03,
        );
      }
    }
    box(0, 3.5, 6, 14, 8, 0.2, 0x332632);
    box(0, 3, 0, 3.25, 0.1, 0.28, 0xffebce, 0.03, 0, 0, true);
  }
  const pos = (i: number) => {
    if (table) return { x: ((i % 5) - 2) * 0.9, y: 0, z: i < 5 ? -1.23 : 1.23 };
    const c = (i % 10) - 4.5,
      row = Math.floor(i / 10);
    return {
      x: c * 0.82 + Math.sign(c) * 0.31,
      y: row * 0.17,
      z: row * 1.05 + 0.95 - c * c * 0.015,
    };
  };
  for (let i = 0; i < count; i++) {
    const { x, y, z } = pos(i);
    if (!table && i % 10 === 0) {
      box(0, y - 0.08, z, 11, 0.16, 1.06, 0x242032);
      box(0, y, z - 0.53, 0.64, 0.02, 0.035, 0xffb867, 0, 0, 0, true);
    }
    const yaw = table ? 0 : x * 0.038;
    const sideFacing = table && i < 5 ? -1 : 1;
    box(x, y + 0.48, z, 0.64, 0.17, 0.56, 0x665782, 0.075, 0, yaw);
    box(
      x,
      y + 0.72,
      z + 0.29 * sideFacing,
      0.64,
      0.88,
      0.18,
      0x433859,
      0.09,
      0.115 * sideFacing,
      yaw,
    );
    box(x, y + 0.31, z, 0.22, 0.44, 0.33, 0x121421);
    for (const side of [-1, 1])
      box(
        x + side * 0.34,
        y + 0.64,
        z,
        0.092,
        0.12,
        0.6,
        0x211d27,
        0.045,
        0,
        yaw,
      );
  }
  for (const { geo, mat, matrices } of meshes.values()) {
    const chairs = new T.InstancedMesh(geo, mat, matrices.length);
    matrices.forEach((m, i) => chairs.setMatrixAt(i, m));
    scene.add(chairs);
  }
  const display = new T.Mesh(
    new T.PlaneGeometry(8, 4),
    new T.MeshBasicMaterial({ color: 0x392c5a }),
  );
  display.position.set(0, 3, -5.75);
  if (table && seat < 5) {
    display.rotation.y = Math.PI;
    display.position.z = 5.75;
  }
  scene.add(display);
  const { x, y, z } = pos(seat);
  camera.position.set(x, y + 1.24, z);
  let disposed = false;
  const draw = () => {
    if (!disposed) renderer.render(scene, camera);
  };
  function look(angle: number) {
    if (table) camera.lookAt(x * 0.55, 1, -z);
    else camera.lookAt(0, 2.65, -5.75);
    camera.rotateY(-angle * 0.18);
    draw();
  }
  function resize() {
    const w = canvas.clientWidth,
      h = canvas.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    draw();
  }
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();
  look(0);
  function load(url: string) {
    new T.TextureLoader().load(
      url,
      (texture) => {
        if (disposed) {
          texture.dispose();
          return;
        }
        texture.colorSpace = T.SRGBColorSpace;
        display.material.map = texture;
        display.material.color.set(0xffffff);
        display.material.needsUpdate = true;
        draw();
      },
      undefined,
      () => {
        if (!disposed && url !== fallback) load(fallback);
      },
    );
  }
  load(image);
  return {
    look,
    dispose() {
      disposed = true;
      observer.disconnect();
      display.geometry.dispose();
      display.material.map?.dispose();
      display.material.dispose();
      materials.forEach((m) => m.dispose());
      meshes.forEach(({ geo }) => geo.dispose());
      scene.children.forEach((child) => {
        if (child instanceof T.InstancedMesh) child.dispose();
      });
      renderer.dispose();
    },
  };
}
