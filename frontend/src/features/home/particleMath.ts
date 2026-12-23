/**
 * The arithmetic of the particle field on the home page: points in 3D, pulled into rings around the
 * pointer, seen in perspective. Positions are CSS pixels from the centre of the canvas, `z` is the
 * distance behind the screen. No DOM here, so every rule of the motion can be tested.
 */

export interface Point {
  x: number;
  y: number;
}

export interface Size {
  width: number;
  height: number;
}

export interface Particle {
  homeX: number;
  homeY: number;
  z: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
  /** Radius on screen of the ring this particle settles on around the pointer. */
  ring: number;
  /** Own direction of the rod and own place in the slow drift. */
  angle: number;
  /** Which ink: 0 to 2 are greys from dark to light, `BRAND_INK` is the brand yellow. */
  ink: number;
}

export interface Pulse {
  at: Point;
  age: number;
}

export interface Field {
  size: Size;
  particles: Particle[];
  /** Where the force is centred, on screen from the canvas centre; it trails the pointer. */
  centre: Point;
  /** 0 without a pointer, 1 with it; eased, so rings form and dissolve without a jump. */
  presence: number;
  pulses: Pulse[];
  time: number;
}

export const BRAND_INK = 3;
export const BRAND_SHARE = 0.15;
export const MAX_STEP = 1 / 30;
export const FOCAL = 500;
export const DEPTH = 600;

const AREA_PER_PARTICLE = 1800;
const MIN_PARTICLES = 90;
const MAX_PARTICLES = 620;

const REACH = 420;
const RINGS = [105, 190, 285];
const CORE = 60;
const HOME_SPRING = 5;
const RING_PULL = 16;
const SWIRL = 150;
const CORE_PUSH = 2600;
const DAMPING = 3.2;
const CENTRE_LAG = 6;
const PARALLAX = 0.06;
const DRIFT = 18;
const PULSE_SPEED = 620;
const PULSE_WIDTH = 70;
const PULSE_KICK = 2600;
const PULSE_LIFE = 1.1;

export function particleCount({ width, height }: Size): number {
  return Math.round(Math.min(MAX_PARTICLES, Math.max(MIN_PARTICLES, (width * height) / AREA_PER_PARTICLE)));
}

export function perspective(z: number): number {
  return FOCAL / (FOCAL + z);
}

/** Where a particle is seen, from the canvas centre. Near particles shift more with the pointer than far ones. */
export function project(field: Field, particle: Particle): Point & { scale: number } {
  const scale = perspective(particle.z);
  const shift = (scale - 0.7) * PARALLAX * field.presence;
  return { x: particle.x * scale - field.centre.x * shift, y: particle.y * scale - field.centre.y * shift, scale };
}

export function createField(size: Size, random: () => number): Field {
  const particles = Array.from({ length: particleCount(size) }, () => {
    const z = random() * DEPTH;
    const scale = perspective(z);
    const homeX = ((random() - 0.5) * size.width) / scale;
    const homeY = ((random() - 0.5) * size.height) / scale;
    const ink = random() < BRAND_SHARE ? BRAND_INK : Math.floor(random() * BRAND_INK);
    const ring = RINGS[Math.floor(random() * RINGS.length)]! + (random() - 0.5) * 16;
    return { homeX, homeY, z, x: homeX, y: homeY, vx: 0, vy: 0, ring, angle: random() * Math.PI, ink };
  });
  return { size, particles, centre: { x: 0, y: 0 }, presence: 0, pulses: [], time: 0 };
}

export function addPulse(field: Field, at: Point): void {
  field.pulses.push({ at, age: 0 });
}

/** How much a particle at this screen distance from the centre feels the pointer: 1 at it, 0 beyond reach. */
function influence(distance: number): number {
  const t = Math.max(0, 1 - distance / REACH);
  return Math.min(1, t * 3);
}

/** Moves the field on by `seconds`. A long gap, such as a return to a hidden tab, counts as one short step. */
export function step(field: Field, seconds: number, pointer: Point | null): void {
  const dt = Math.min(Math.max(seconds, 0), MAX_STEP);
  field.time += dt;
  const follow = 1 - Math.exp(-dt * CENTRE_LAG);
  if (pointer) {
    // A field that was idle starts where the pointer appears instead of sweeping in from the middle.
    if (field.presence < 0.01) field.centre = { ...pointer };
    field.centre.x += (pointer.x - field.centre.x) * follow;
    field.centre.y += (pointer.y - field.centre.y) * follow;
  }
  field.presence += ((pointer ? 1 : 0) - field.presence) * (1 - Math.exp(-dt * 3));
  for (const pulse of field.pulses) pulse.age += dt;
  field.pulses = field.pulses.filter((pulse) => pulse.age < PULSE_LIFE);

  const damping = Math.exp(-DAMPING * dt);
  for (const p of field.particles) {
    const seen = project(field, p);
    const dx = seen.x - field.centre.x;
    const dy = seen.y - field.centre.y;
    const distance = Math.hypot(dx, dy) || 1;
    const ux = dx / distance;
    const uy = dy / distance;
    const weight = influence(distance) * field.presence;

    const goalX = p.homeX + Math.sin(field.time * 0.35 + p.angle * 5) * DRIFT;
    const goalY = p.homeY + Math.cos(field.time * 0.29 + p.angle * 7) * DRIFT;
    const home = HOME_SPRING * (1 - weight * 0.95);
    let ax = (goalX - p.x) * home;
    let ay = (goalY - p.y) * home;

    const radial = (p.ring - distance) * RING_PULL * weight;
    const push = distance < CORE ? (1 - distance / CORE) * CORE_PUSH * field.presence : 0;
    const swirl = SWIRL * weight;
    ax += (ux * (radial + push) - uy * swirl) / seen.scale;
    ay += (uy * (radial + push) + ux * swirl) / seen.scale;

    for (const pulse of field.pulses) {
      const px = seen.x - pulse.at.x;
      const py = seen.y - pulse.at.y;
      const away = Math.hypot(px, py) || 1;
      const off = Math.abs(away - pulse.age * PULSE_SPEED);
      if (off >= PULSE_WIDTH) continue;
      const kick = ((1 - off / PULSE_WIDTH) * (1 - pulse.age / PULSE_LIFE) * PULSE_KICK) / seen.scale;
      ax += (px / away) * kick;
      ay += (py / away) * kick;
    }

    p.vx = (p.vx + ax * dt) * damping;
    p.vy = (p.vy + ay * dt) * damping;
    p.x += p.vx * dt;
    p.y += p.vy * dt;
  }
}

/** How strongly the pointer holds what is seen at this place, from 0 to 1. */
export function hold(field: Field, seen: Point): number {
  return influence(Math.hypot(seen.x - field.centre.x, seen.y - field.centre.y)) * field.presence;
}

/** The rod of a particle: its own direction when far from the pointer, along the ring when near. */
export function direction(field: Field, particle: Particle, seen: Point): Point {
  const own = { x: Math.cos(particle.angle + field.time * 0.1), y: Math.sin(particle.angle + field.time * 0.1) };
  const dx = seen.x - field.centre.x;
  const dy = seen.y - field.centre.y;
  const distance = Math.hypot(dx, dy) || 1;
  const weight = hold(field, seen);
  const tangent = { x: -dy / distance, y: dx / distance };
  // A rod has no head, so either sense of the tangent will do; take the one that turns it least.
  const sense = own.x * tangent.x + own.y * tangent.y < 0 ? -1 : 1;
  const x = own.x * (1 - weight) + tangent.x * sense * weight;
  const y = own.y * (1 - weight) + tangent.y * sense * weight;
  const length = Math.hypot(x, y) || 1;
  return { x: x / length, y: y / length };
}

export interface Rod {
  length: number;
  width: number;
  alpha: number;
}

/**
 * Strength of the drawing behind the words in the middle of the page: faint inside the block that
 * holds the title and the composer, full a short way outside it.
 */
export function veil(seen: Point, size: Size): number {
  const halfWidth = Math.min(420, size.width / 2);
  const halfHeight = 190;
  const reach = Math.hypot(seen.x / halfWidth, seen.y / halfHeight);
  return Math.min(1, Math.max(0.12, (reach - 0.8) / 0.55));
}

/** Near particles are long, thick and solid, far ones small and faint; the pointer brings them out. */
export function rod(scale: number, held = 0): Rod {
  const near = (scale - perspective(DEPTH)) / (1 - perspective(DEPTH));
  return { length: (2.5 + near * 8) * (1 + held * 0.4), width: 1.2 + near * 2.2, alpha: Math.min(1, 0.3 + near * 0.65 + held * 0.25) };
}
