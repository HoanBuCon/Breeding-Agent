import { useEffect, useRef } from "react";
import { useTheme } from "./ThemeProvider";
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
  type Reading,
} from "./particleMath";

const MAX_PIXEL_RATIO = 2;
const REDUCED_MOTION = "(prefers-reduced-motion: reduce)";
/** Inks in the order of `Particle.ink`, read from the theme so the field changes with it. */
const INK_TOKENS = ["--foreground", "--muted-foreground", "--border-strong", "--brand"];
/** A press on one of these is meant for it, not for the background. */
const NOT_BACKGROUND =
  "a, button, input, textarea, select, form, header, aside, nav, [role=menu], [role=dialog], [data-message]";

/** How far along its tangent the handle of a Bézier curve lies when it stands in for a quarter circle, in radii. */
const QUARTER = 0.5523;

/**
 * A drop: round behind, drawn out to a point toward `along`. Without a tail it is a circle, and it
 * changes from one to the other without a jump.
 */
function traceDrop(context: CanvasRenderingContext2D, at: Point, along: Point, radius: number, tail: number) {
  const point = (forward: number, aside: number): [number, number] => [
    at.x + along.x * forward - along.y * aside,
    at.y + along.y * forward + along.x * aside,
  ];
  const tip = radius + tail;
  const handle = radius * QUARTER;
  const blunt = handle * Math.max(0, 1 - tail / radius);
  const neck = tip - tail * 0.6;
  const heading = Math.atan2(along.y, along.x);
  context.beginPath();
  context.arc(at.x, at.y, radius, heading + Math.PI / 2, heading - Math.PI / 2);
  context.bezierCurveTo(...point(handle, -radius), ...point(neck, -blunt), ...point(tip, 0));
  context.bezierCurveTo(...point(neck, blunt), ...point(handle, radius), ...point(0, radius));
}

function draw(context: CanvasRenderingContext2D, field: Field, inks: string[], reading: Reading) {
  const { width, height } = field.size;
  context.clearRect(0, 0, width, height);
  for (const particle of field.particles) {
    const seen = project(field, particle);
    const { width: thickness, stretch, alpha } = dot(seen.scale, hold(field, seen));
    const at = { x: width / 2 + seen.x, y: height / 2 + seen.y };
    context.globalAlpha = alpha * veil(seen, field.size, reading) * (particle.ink === BRAND_INK ? 1 : 0.8);
    context.fillStyle = inks[particle.ink]!;
    traceDrop(context, at, toCentre(field, seen), thickness / 2, stretch);
    context.fill();
  }
}

/**
 * The background of the home page and of the chat, for whoever has it on (the theme menu). It is decoration only: hidden from assistive technology, it takes
 * no pointer events (it listens on the window), stands still for people who ask for less motion and
 * stops while the tab is hidden.
 */
export function ParticleField({ reading }: { reading: Reading }) {
  const { particles } = useTheme();
  return particles ? <ParticleCanvas reading={reading} /> : null;
}

function ParticleCanvas({ reading }: { reading: Reading }) {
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
    const paint = () => field && draw(context, field, inks, reading);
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
  }, [reading]);

  return <canvas ref={canvasRef} aria-hidden className="pointer-events-none absolute inset-0 -z-10 size-full" />;
}
