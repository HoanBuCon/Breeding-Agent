import { describe, expect, it } from "vitest";
import { addPulse, BRAND_INK, createField, direction, MAX_STEP, particleCount, project, rod, step, veil, type Field, type Particle } from "./particleMath";

const SIZE = { width: 1366, height: 724 };

/** A repeatable stand-in for Math.random. */
function seeded(seed = 7) {
  return () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };
}

/** A field of one particle at screen depth 0, at home at (x, 0). */
function alone(x: number, ring = 150): { field: Field; p: Particle } {
  const field = createField(SIZE, seeded());
  const p: Particle = { homeX: x, homeY: 0, z: 0, x, y: 0, vx: 0, vy: 0, ring, angle: 0, ink: 0 };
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

describe("motion", () => {
  it("draws a particle in reach onto its ring around the pointer", () => {
    const { field, p } = alone(260, 150);
    run(field, 4, CENTRE);
    expect(Math.abs(radius(p) - 150)).toBeLessThan(25);
  });

  it("pushes a particle out of the middle", () => {
    // Its own ring is inside the core, so only the push can carry it out.
    const { field, p } = alone(10, 10);
    run(field, 1.5, CENTRE);
    expect(radius(p)).toBeGreaterThan(30);
  });

  it("circles the pointer", () => {
    const { field, p } = alone(150, 150);
    run(field, 1, CENTRE);
    expect(p.y).toBeGreaterThan(20);
  });

  it("returns home once the pointer leaves", () => {
    const { field, p } = alone(260, 100);
    run(field, 3, CENTRE);
    expect(radius(p)).toBeLessThan(200);
    run(field, 8, null);
    expect(Math.hypot(p.x - 260, p.y)).toBeLessThan(45);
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
  it("lays a rod along the ring near the pointer and leaves it alone far away", () => {
    const { field, p } = alone(150);
    field.presence = 1;
    expect(Math.abs(direction(field, p, { x: 100, y: 0 }).y)).toBeGreaterThan(0.6);
    expect(direction(field, p, { x: 900, y: 0 }).x).toBeCloseTo(1);
  });

  it("shows nearer particles larger and more solid", () => {
    const { field, p } = alone(200);
    const near = project(field, p);
    const far = project(field, { ...p, z: 600 });
    expect(far.x).toBeLessThan(near.x);
    for (const key of ["length", "width", "alpha"] as const) {
      expect(rod(near.scale)[key]).toBeGreaterThan(rod(far.scale)[key]);
    }
  });

  it("brings out what the pointer holds", () => {
    expect(rod(0.8, 1).length).toBeGreaterThan(rod(0.8).length);
    expect(rod(0.8, 1).alpha).toBeGreaterThan(rod(0.8).alpha);
  });

  it("fades behind the title and the composer", () => {
    expect(veil(CENTRE, SIZE)).toBeLessThan(0.2);
    expect(veil({ x: 340, y: 0 }, SIZE)).toBeLessThan(0.2);
    expect(veil({ x: 640, y: 300 }, SIZE)).toBe(1);
  });
});
