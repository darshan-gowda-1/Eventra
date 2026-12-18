import { useEffect, useRef } from "react";

// Positions are in the original 1672 x 941 stage plate's coordinate system.
// Keep the light field and rig on the same plane as it crops at each breakpoint.
export function ShowLights({ running }: { running: boolean }) {
  const surface = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = surface.current!;
    const ctx = canvas.getContext("2d");
    if (!running) return;
    const compact = window.innerWidth < 800;
    if (ctx) {
      canvas.width = compact ? 836 : 1338;
      canvas.height = compact ? 471 : 753;
      ctx.scale(canvas.width / 1672, canvas.height / 941);
    }
    if (!ctx || !running) return;
    const sparks = Array.from({ length: 420 }, (_, i) => ({
      x: [484, 514, 609, 644, 684, 989, 1027, 1062, 1160, 1184][i % 10],
      phase: Math.random(),
      velocity: Math.random() * 28 - 14,
      peak: 30 + Math.random() * 65,
    }));
    const crowd = Array.from({ length: compact ? 460 : 850 }, () => ({
      x: Math.random() * 1672,
      y: 515 + Math.random() * 330,
      phase: Math.random() * 50,
    }));
    let frame = 0,
      visible = false,
      last = 0;
    function draw(now: number) {
      frame = requestAnimationFrame(draw);
      if (now - last < 40 || !ctx) return;
      last = now;
      const t = now * 0.001;
      ctx.clearRect(0, 0, 1672, 941);
      ctx.globalCompositeOperation = "lighter";
      for (let i = 0; i < 16; i++) {
        const x = 620 + (i % 4) * 142 + ((i % 3) - 1) * 26;
        ctx.save();
        ctx.translate(x, 323);
        ctx.rotate((x - 836) * 0.002 + Math.sin(t * 0.53 + i * 0.9) * 0.55);
        const g = ctx.createLinearGradient(0, 0, 0, -510);
        g.addColorStop(
          0,
          i % 2 ? "rgba(255,35,158,.7)" : "rgba(96,150,255,.65)",
        );
        g.addColorStop(1, "rgba(86,50,250,0)");
        ctx.fillStyle = g;
        for (const width of [3, 17, 34]) {
          ctx.globalAlpha = 4 / (width + 3);
          ctx.beginPath();
          ctx.moveTo(-1, 0);
          ctx.lineTo(-width, -510);
          ctx.lineTo(width, -510);
          ctx.lineTo(1, 0);
          ctx.fill();
        }
        ctx.restore();
      }
      ctx.fillStyle = "#ffe0ac";
      for (const p of sparks) {
        const a = (p.phase + t * 0.95) % 1;
        ctx.globalAlpha = (1 - a) * (0.6 + 0.4 * Math.cos(t * 2 + p.x));
        ctx.fillRect(
          p.x + p.velocity * a,
          476 - 4 * p.peak * a * (1 - a),
          1.65,
          4,
        );
      }
      ctx.fillStyle = "#fff";
      for (const p of crowd) {
        if (Math.abs(p.x - 836) < 55) continue;
        ctx.globalAlpha =
          Math.pow((1 + Math.sin(t * 2.6 + p.phase)) / 2, 9) * 0.9;
        ctx.fillRect(p.x, p.y, 2, 2);
      }
    }
    function schedule() {
      cancelAnimationFrame(frame);
      if (visible && !document.hidden) frame = requestAnimationFrame(draw);
    }
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      schedule();
    });
    observer.observe(canvas);
    document.addEventListener("visibilitychange", schedule);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      document.removeEventListener("visibilitychange", schedule);
    };
  }, [running]);
  return <canvas ref={surface} aria-hidden="true" width="1672" height="941" />;
}
