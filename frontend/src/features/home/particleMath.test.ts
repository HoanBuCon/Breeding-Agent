import { describe, expect, it } from "vitest";
import {
  addPulse,
  BRAND_INK,
  CORE,
  createField,
  dot,
  drawnIn,
  hold,
  MAX_STEP,
  particleCount,
  project,
  REACH,
  step,
  toCentre,
  veil,
  type Field,
  type Particle,
} from "./particleMath";

const SIZE = { width: 1366, height: 724 };

/** A repeatable stand-in for Math.random. */
function seeded(seed = 7) {
  return () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };
}

/** A field of one particle at screen depth 0, at home at (x, 0). */
function alone(x: number): { field: Field; p: Particle } {
  const field = createField(SIZE, seeded());
  const p: Particle = { homeX: x, homeY: 0, z: 0, x, y: 0, vx: 0, vy: 0, phase: 0, ink: 0 };
  field.particles = [p];
  return { field, p };
}

function run(field: Field, seconds: number, pointer: { x: number; y: number } | null) {
  for (let t = 0; t < seconds; t += MAX_STEP) step(field, MAX_STEP, pointer);
}

const radius = (p: Particle) => Math.hypot(p.x, p.y);
const CENTRE = { x: 0, y: 0 };

describe("how many particles", () => {
  it("is a few hundred on a desktop, fewer on a phone, and bounded", () => {
    expect(particleCount(SIZE)).toBeGreaterThan(300);
    expect(particleCount({ width: 375, height: 700 })).toBeLessThan(particleCount(SIZE) / 2);
    expect(particleCount({ width: 10, height: 10 })).toBe(90);
    expect(particleCount({ width: 4000, height: 3000 })).toBe(620);
  });

  it("colours about one in seven with the brand", () => {
    const { particles } = createField(SIZE, seeded());
    const share = particles.filter((p) => p.ink === BRAND_INK).length / particles.length;
    expect(share).toBeGreaterThan(0.1);
    expect(share).toBeLessThan(0.21);
  });
});

describe("where the dots are", () => {
  it("covers the page evenly", () => {
    const { particles } = createField(SIZE, seeded());
    const field = createField(SIZE, seeded());
    const quarters = [0, 0, 0, 0];
    for (const p of particles) {
      const seen = project(field, p);
      quarters[(seen.x > 0 ? 1 : 0) + (seen.y > 0 ? 2 : 0)]! += 1;
    }
    for (const count of quarters) expect(Math.abs(count / particles.length - 0.25)).toBeLessThan(0.04);
  });

  it("draws a dot nearer to the pointer, but never into the core", () => {
    for (const x of [160, 220, 300]) {
      const rest = drawnIn({ x, y: 0 }, CENTRE, 0);
      expect(Math.hypot(rest.x, rest.y)).toBeLessThan(x);
    }
    for (const x of [0, 5, 60]) {
      const rest = drawnIn({ x, y: 0 }, CENTRE, 0);
      expect(Math.hypot(rest.x, rest.y)).toBeGreaterThanOrEqual(CORE * 0.9);
    }
  });

  it("does not move a dot out of reach, and has no jump at the edge", () => {
    expect(drawnIn({ x: REACH, y: 0 }, CENTRE, 0)).toEqual({ x: REACH, y: 0 });
    const inside = drawnIn({ x: REACH - 1, y: 0 }, CENTRE, 0);
    expect(Math.hypot(inside.x - REACH, inside.y)).toBeLessThan(4);
  });
});

describe("motion", () => {
  it("carries a particle in reach toward the pointer and a little around it", () => {
    const { field, p } = alone(220);
    run(field, 4, CENTRE);
    expect(radius(p)).toBeLessThan(200);
    expect(p.y).toBeGreaterThan(20);
  });

  it("pushes a particle out of the middle", () => {
    const { field, p } = alone(10);
    run(field, 3, CENTRE);
    expect(radius(p)).toBeGreaterThan(CORE * 0.8);
  });

  it("returns home once the pointer leaves", () => {
    const { field, p } = alone(220);
    run(field, 3, CENTRE);
    expect(radius(p)).toBeLessThan(200);
    run(field, 8, null);
    expect(Math.hypot(p.x - 220, p.y)).toBeLessThan(30);
  });

  it("keeps drifting without a pointer", () => {
    const { field, p } = alone(300);
    run(field, 3, null);
    const before = { x: p.x, y: p.y };
    run(field, 3, null);
    expect(Math.hypot(p.x - before.x, p.y - before.y)).toBeGreaterThan(2);
  });

  it("moves the centre of the field after the pointer, not with it", () => {
    const { field } = alone(300);
    step(field, MAX_STEP, CENTRE);
    run(field, 1, CENTRE);
    step(field, MAX_STEP, { x: 400, y: 0 });
    expect(field.centre.x).toBeGreaterThan(0);
    expect(field.centre.x).toBeLessThan(200);
  });

  it("counts a long gap as one short step", () => {
    const [late, short] = [alone(260), alone(260)];
    step(late.field, 30, CENTRE);
    step(short.field, MAX_STEP, CENTRE);
    expect(late.p.x).toBe(short.p.x);
    expect(late.field.time).toBe(MAX_STEP);
  });

  it("is pushed away by a pulse, which dies out", () => {
    const { field, p } = alone(100);
    addPulse(field, CENTRE);
    run(field, 0.4, null);
    expect(p.x).toBeGreaterThan(115);
    run(field, 1, null);
    expect(field.pulses).toHaveLength(0);
  });
});

describe("how it is drawn", () => {
  it("is round away from the pointer and stretched toward it, by no more than its own width", () => {
    const { field } = alone(150);
    field.presence = 1;
    expect(dot(1, hold(field, { x: REACH, y: 0 })).stretch).toBe(0);
    const near = dot(1, hold(field, { x: CORE, y: 0 }));
    expect(near.stretch).toBeGreaterThan(near.width * 0.8);
    expect(near.stretch).toBeLessThanOrEqual(near.width);
    expect(toCentre(field, { x: 100, y: 0 }).x).toBeCloseTo(-1);
    expect(toCentre(field, { x: 0, y: 100 }).y).toBeCloseTo(-1);
  });

  it("is round everywhere without a pointer", () => {
    const { field } = alone(150);
    expect(dot(1, hold(field, { x: 10, y: 0 })).stretch).toBe(0);
  });

  it("shows nearer particles larger and more solid", () => {
    const { field, p } = alone(200);
    const near = project(field, p);
    const far = project(field, { ...p, z: 600 });
    expect(far.x).toBeLessThan(near.x);
    for (const key of ["width", "alpha"] as const) {
      expect(dot(near.scale)[key]).toBeGreaterThan(dot(far.scale)[key]);
    }
  });

  it("brings out what the pointer holds", () => {
    expect(dot(0.8, 1).width).toBeGreaterThan(dot(0.8).width);
    expect(dot(0.8, 1).alpha).toBeGreaterThan(dot(0.8).alpha);
  });

  it("fades behind the title and the composer", () => {
    expect(veil(CENTRE, SIZE)).toBeLessThan(0.2);
    expect(veil({ x: 340, y: 0 }, SIZE)).toBeLessThan(0.2);
    expect(veil({ x: 640, y: 300 }, SIZE)).toBe(1);
  });
});
