import * as T from "three";
import { sections } from "./concert";
import { block, position, stage, vector } from "./layout";
import { createShow } from "./show";
import { installFittings } from "./fittings";
export type Zone = (typeof sections)[number];
type View = {
  section?: Zone;
  seat?: number;
  pan: number;
  zoom: number;
  playing: boolean;
  tour?: boolean;
};

export function buildVenue(
  canvas: HTMLCanvasElement,
  choose: (s: Zone) => void,
) {
  const renderer = new T.WebGLRenderer({
    canvas,
    antialias: window.innerWidth > 760 && navigator.hardwareConcurrency > 4,
    alpha: true,
  });
  const context = renderer.getContext() as WebGL2RenderingContext;
  const debug = context.getExtension("WEBGL_debug_renderer_info");
  const software =
    debug &&
    /swiftshader|llvmpipe/i.test(
      context.getParameter(debug.UNMASKED_RENDERER_WEBGL),
    );
  const quality = software ? 0.68 : Math.min(devicePixelRatio, 1.35);
  renderer.setPixelRatio(quality);
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(44, 1, 0.06, 170);
  const { targets, glow } = installFittings(scene, !!software);
  let disposed = false,
    frame = 0,
    previousTime = 0,
    elapsed = 0,
    rotation = 0;
  let state: View = { pan: 0, zoom: 1, playing: false };
  const path = new T.CatmullRomCurve3(
    [
      vector(1, 6.8, 15),
      vector(-9, 9.4, 11),
      vector(-6, 5.2, 2),
      vector(0, 3.4, -3),
      vector(7, 5.9, 2),
      vector(11, 10.4, 12),
      vector(0, 14, 22),
    ],
    true,
  );
  const focus = vector(0, 4.2, 0),
    dolly = vector(0, 0, 0);
  let blend = 0,
    tourTime = 0,
    initialized = false;
  let yaw = 0,
    zoom = 1,
    dragging = false;
  let fence: WebGLSync | null = null;
  const show = createShow(
    scene,
    () => {
      if (!disposed && !state.playing) render(true);
    },
    !!software,
  );
  function render(move: boolean) {
    const w = canvas.clientWidth,
      h = canvas.clientHeight;
    if (!w || !h) return;
    const { section, seat } = state;
    if (move) {
      camera.aspect = w / h;
      const ratio = Math.min(
        quality,
        Math.sqrt((software ? 235000 : 2100000) / (w * h)),
      );
      if (renderer.getPixelRatio() !== ratio) renderer.setPixelRatio(ratio);
      if (
        canvas.width !== Math.floor(w * ratio) ||
        canvas.height !== Math.floor(h * ratio)
      )
        renderer.setSize(w, h, false);
      if (section && seat !== undefined) {
        camera.position.copy(position(section, seat)).y += 1.45;
        camera.fov = 67;
        camera.zoom = 1;
        camera.lookAt(stage);
        camera.rotateY(yaw);
      } else {
        const angle = T.MathUtils.clamp(yaw, -0.48, 0.48);
        camera.position.set(33 * Math.sin(angle), 23, 33 * Math.cos(angle));
        // The closed rail uses arc-length sampling for constant traveling speed.
        // Blend the position, sight line and lens together on exit.
        if (blend > 0) {
          path.getPointAt((tourTime / 42) % 1, dolly);
          dolly.z += 13;
          dolly.applyAxisAngle(T.Object3D.DEFAULT_UP, yaw);
          dolly.z -= 13;
          camera.position.lerp(dolly, blend);
        }
        focus.set(0, 4.2, 0).lerp(stage, blend);
        camera.lookAt(focus);
        camera.fov = T.MathUtils.lerp(44, w < 720 ? 74 : 52, blend);
        camera.zoom = T.MathUtils.lerp(
          zoom * Math.min(1.09, camera.aspect / (w < 720 ? 1.56 : 1.81)),
          1,
          blend,
        );
      }
      camera.updateProjectionMatrix();
    }
    show.update(elapsed, camera, canvas.height);
    glow.intensity = 215 + 74 * Math.sin(elapsed * 2.15);
    glow.color.setHSL(
      0.98 - 0.32 * (1 - Math.cos(elapsed * 0.39)) * 0.5,
      0.96,
      0.61,
    );
    glow.position.x = 5 * Math.sin(elapsed * 0.71);
    renderer.render(scene, camera);
    // Avoid building a queue of expensive frames on integrated/software GPUs.
    if (fence) context.deleteSync(fence);
    fence = context.fenceSync(context.SYNC_GPU_COMMANDS_COMPLETE, 0);
    context.flush();
    if (move && !section) {
      const pins =
        canvas.parentElement?.querySelectorAll<HTMLButtonElement>(".pin");
      pins?.forEach((pin, i) => {
        const p = block(sections[i])
          .center.add(vector(0, 1, 0))
          .project(camera);
        const x = ((1 + p.x) * w) / 2,
          y = canvas.offsetTop + ((1 - p.y) * h) / 2;
        const edge = pin.offsetWidth / 2 + 6;
        pin.dataset.projected = "true";
        pin.style.left = T.MathUtils.clamp(x, edge, w - edge) + "px";
        pin.style.top =
          T.MathUtils.clamp(
            y - (w < 720 ? 0 : 36),
            50,
            canvas.offsetTop + h - 52,
          ) + "px";
      });
    }
  }
  function schedule() {
    if (!frame && !disposed && !document.hidden)
      frame = requestAnimationFrame(animate);
  }
  function animate(now: number) {
    frame = 0;
    if (
      fence &&
      context.clientWaitSync(fence, 0, 0) === context.TIMEOUT_EXPIRED
    ) {
      schedule();
      return;
    }
    const dt = Math.min((now - previousTime) * 0.001, 0.1);
    if (dt < (software ? 0.083 : 0.031) && !dragging) {
      schedule();
      return;
    }
    previousTime = now;
    const target = state.pan + rotation;
    const destination = state.tour ? 1 : 0;
    const move =
      target !== yaw ||
      zoom !== state.zoom ||
      blend !== destination ||
      !!state.tour;
    if (state.playing && state.tour) tourTime += dt;
    blend = T.MathUtils.damp(blend, destination, 5, dt);
    if (Math.abs(blend - destination) < 0.001) blend = destination;
    if (move) {
      const ease = state.playing && !dragging ? 1 - Math.exp(-dt * 11) : 1;
      yaw = T.MathUtils.lerp(yaw, target, ease);
      zoom = T.MathUtils.lerp(zoom, state.zoom, ease);
      if (Math.abs(yaw - target) < 0.0005) yaw = target;
      if (Math.abs(zoom - state.zoom) < 0.0005) zoom = state.zoom;
    }
    if (state.playing) elapsed += dt;
    render(move);
    if (state.playing || yaw !== target || zoom !== state.zoom) schedule();
  }
  const observer = new ResizeObserver(() => {
    if (!initialized) return;
    const ratio = renderer.getPixelRatio();
    if (
      canvas.width !== Math.floor(canvas.clientWidth * ratio) ||
      canvas.height !== Math.floor(canvas.clientHeight * ratio)
    )
      render(true);
  });
  observer.observe(canvas);
  function visibility() {
    if (document.hidden) {
      cancelAnimationFrame(frame);
      frame = 0;
    } else schedule();
  }
  document.addEventListener("visibilitychange", visibility);
  let start = 0,
    previous = 0;
  canvas.onpointerdown = (e) => {
    dragging = true;
    start = e.clientX;
    previous = rotation;
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove = (e) => {
    if (!canvas.hasPointerCapture(e.pointerId)) return;
    const limit = state.section ? 1.2 : 0.42;
    rotation = T.MathUtils.clamp(
      previous + (e.clientX - start) * 0.004,
      -limit,
      limit,
    );
    schedule();
  };
  canvas.onpointercancel = () => {
    dragging = false;
  };
  canvas.onpointerup = (e) => {
    dragging = false;
    if (state.tour || state.section || Math.abs(e.clientX - start) > 4) return;
    const rect = canvas.getBoundingClientRect(),
      ray = new T.Raycaster();
    ray.setFromCamera(
      new T.Vector2(
        (2 * (e.clientX - rect.left)) / rect.width - 1,
        1 - (2 * (e.clientY - rect.top)) / rect.height,
      ),
      camera,
    );
    const hit = ray.intersectObjects(targets)[0];
    if (hit) choose(hit.object.userData.section);
  };
  return {
    update(next: View) {
      if (!initialized || !next.playing) blend = next.tour ? 1 : 0;
      initialized = true;
      state = next;
      if (!state.playing) {
        cancelAnimationFrame(frame);
        frame = 0;
        yaw = rotation + state.pan;
        zoom = state.zoom;
      }
      render(true);
      if (state.playing) schedule();
    },
    dispose() {
      disposed = true;
      cancelAnimationFrame(frame);
      observer.disconnect();
      document.removeEventListener("visibilitychange", visibility);
      canvas.onpointerdown =
        canvas.onpointermove =
        canvas.onpointerup =
        canvas.onpointercancel =
          null;
      scene.traverse((obj) => {
        if (obj instanceof T.Mesh || obj instanceof T.Points) {
          obj.geometry.dispose();
          obj.material.dispose();
        }
        if (obj instanceof T.InstancedMesh) obj.dispose();
      });
      if (fence) context.deleteSync(fence);
      show.dispose();
      renderer.dispose();
    },
  };
}
