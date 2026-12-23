import { useEffect, useRef } from "react";
import {
  addPulse,
  BRAND_INK,
  createField,
  dot,
  hold,
  project,
  step,
  toCentre,
  veil,
  type Field,
  type Point,
} from "./particleMath";

const MAX_PIXEL_RATIO = 2;
const REDUCED_MOTION = "(prefers-reduced-motion: reduce)";
/** Inks in the order of `Particle.ink`, read from the theme so the field changes with it. */
const INK_TOKENS = ["--foreground", "--muted-foreground", "--border-strong", "--brand"];
/** A press on one of these is meant for it, not for the background. */
const NOT_BACKGROUND = "a, button, input, textarea, select, form, header, aside, nav, [role=menu]";

function draw(context: CanvasRenderingContext2D, field: Field, inks: string[]) {
  const { width, height } = field.size;
  context.clearRect(0, 0, width, height);
  context.lineCap = "round";
  for (const particle of field.particles) {
    const seen = project(field, particle);
    const { width: thickness, stretch, alpha } = dot(seen.scale, hold(field, seen));
    const along = toCentre(field, seen);
    const x = width / 2 + seen.x;
    const y = height / 2 + seen.y;
    context.globalAlpha = alpha * veil(seen, field.size) * (particle.ink === BRAND_INK ? 1 : 0.8);
    context.strokeStyle = inks[particle.ink]!;
    context.lineWidth = thickness;
    // Round caps turn a line of nearly no length into a round dot; a line of none is not drawn at all.
    const half = Math.max(stretch, 0.01) / 2;
    context.beginPath();
    context.moveTo(x - along.x * half, y - along.y * half);
    context.lineTo(x + along.x * half, y + along.y * half);
    context.stroke();
  }
}

/**
 * The background of the home page. It is decoration only: hidden from assistive technology, it takes
 * no pointer events (it listens on the window), stands still for people who ask for less motion and
 * stops while the tab is hidden.
 */
export function ParticleField() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    const still = window.matchMedia?.(REDUCED_MOTION).matches ?? false;
    let inks: string[] = [];
    let field: Field | null = null;
    let pointer: Point | null = null;
    let frame = 0;
    let last: number | null = null;

    const readInks = () => {
      const style = getComputedStyle(canvas);
      inks = INK_TOKENS.map((token) => style.getPropertyValue(token).trim());
    };
    const paint = () => field && draw(context, field, inks);
    const resize = () => {
      const { width, height } = canvas.getBoundingClientRect();
      const ratio = Math.min(window.devicePixelRatio || 1, MAX_PIXEL_RATIO);
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      // A phone changes only the height when its address bar comes and goes: keep the particles where they are.
      if (field && field.size.width === width) field.size = { width, height };
      else field = createField({ width, height }, Math.random);
      paint();
    };
    const tick = (now: number) => {
      if (field) step(field, last === null ? 0 : (now - last) / 1000, pointer);
      last = now;
      paint();
      frame = requestAnimationFrame(tick);
    };
    const start = () => {
      cancelAnimationFrame(frame);
      last = null;
      if (!still && !document.hidden) frame = requestAnimationFrame(tick);
    };

    const fromCentre = (event: PointerEvent): Point => {
      const box = canvas.getBoundingClientRect();
      return { x: event.clientX - box.left - box.width / 2, y: event.clientY - box.top - box.height / 2 };
    };
    const move = (event: PointerEvent) => {
      pointer = fromCentre(event);
    };
    const leave = (event: PointerEvent) => {
      if (event.relatedTarget === null) pointer = null;
    };
    const lift = (event: PointerEvent) => {
      if (event.pointerType === "touch") pointer = null;
    };
    const press = (event: PointerEvent) => {
      if (!field || (event.target instanceof Element && event.target.closest(NOT_BACKGROUND))) return;
      pointer = fromCentre(event);
      addPulse(field, pointer);
    };

    readInks();
    resize();
    start();
    const theme = new MutationObserver(() => {
      readInks();
      paint();
    });
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    const box = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(resize);
    box?.observe(canvas);
    const events = still
      ? []
      : ([
          [window, "pointermove", move],
          [window, "pointerout", leave],
          [window, "pointerup", lift],
          [window, "pointercancel", lift],
          [window, "pointerdown", press],
          [document, "visibilitychange", start],
        ] as const);
    for (const [target, type, listener] of events) target.addEventListener(type, listener as EventListener);

    return () => {
      cancelAnimationFrame(frame);
      theme.disconnect();
      box?.disconnect();
      for (const [target, type, listener] of events) target.removeEventListener(type, listener as EventListener);
    };
  }, []);

  return <canvas ref={canvasRef} aria-hidden className="pointer-events-none absolute inset-0 -z-10 size-full" />;
}
