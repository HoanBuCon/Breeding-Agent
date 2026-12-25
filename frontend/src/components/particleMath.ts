/**
 * The arithmetic of the particle field on the home page: dots in 3D, drawn in by the pointer as by a
 * mass and stretched toward it into a drop, seen in perspective. Positions are CSS pixels from the
 * centre of the canvas, `z` is the distance behind the screen. No DOM here, so every rule of the
 * motion can be tested.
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
  /** Own place in the slow drift, in radians. */
  phase: number;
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
  /** 0 without a pointer, 1 with it; eased, so the pull comes and goes without a jump. */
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

/** Screen distance at which the pull of the pointer ends. */
export const REACH = 340;
/** Nothing rests nearer to the pointer than this. */
export const CORE = 76;
/** Above 1, so that the pull is strongest half way in and fades at both ends. */
const PULL = 2.2;
/** How far around the pointer a dot is carried on its way in, in radians. */
const TWIST = 0.5;
/** Length of the tail of a dot that is held fast, in widths of that dot. */
const TAIL = 2.4;
const BREATH = 0.06;
const SPRING = 7;
const DAMPING = 3.6;
const CENTRE_LAG = 6;
const PARALLAX = 0.06;
const DRIFT = 14;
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

/** One dot in each cell of a grid, off its middle by chance: even cover without clumps or visible rows. */
export function createField(size: Size, random: () => number): Field {
  const count = particleCount(size);
  const columns = Math.max(1, Math.round(Math.sqrt((count * size.width) / Math.max(1, size.height))));
  const rows = Math.ceil(count / columns);
  const particles = Array.from({ length: count }, (_, index) => {
    const z = random() * DEPTH;
    const scale = perspective(z);
    const across = ((index % columns) + 0.1 + random() * 0.8) / columns - 0.5;
    const down = (Math.floor(index / columns) + 0.1 + random() * 0.8) / rows - 0.5;
    const homeX = (across * size.width) / scale;
    const homeY = (down * size.height) / scale;
    const ink = random() < BRAND_SHARE ? BRAND_INK : Math.floor(random() * BRAND_INK);
    return { homeX, homeY, z, x: homeX, y: homeY, vx: 0, vy: 0, phase: random() * Math.PI * 2, ink };
  });
  return { size, particles, centre: { x: 0, y: 0 }, presence: 0, pulses: [], time: 0 };
}

export function addPulse(field: Field, at: Point): void {
  field.pulses.push({ at, age: 0 });
}

/**
 * Where a dot that belongs at `home` rests while the pointer is at `centre`, both on screen: nearer to
 * it and a little around it, never inside the core, and exactly at home from `REACH` on.
 */
export function drawnIn(home: Point, centre: Point, time: number): Point {
  const dx = home.x - centre.x;
  const dy = home.y - centre.y;
  const distance = Math.hypot(dx, dy);
  if (distance >= REACH) return home;
  const t = distance / REACH;
  const core = CORE * (1 + Math.sin(time * 1.1) * BREATH * (1 - t));
  const radius = core + (REACH - core) * t ** PULL;
  const angle = Math.atan2(dy, dx) + TWIST * (1 - t) * (1 + Math.sin(time * 0.4) * 0.4);
  return { x: centre.x + Math.cos(angle) * radius, y: centre.y + Math.sin(angle) * radius };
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
    const home = {
      x: (p.homeX + Math.sin(field.time * 0.35 + p.phase) * DRIFT) * seen.scale,
      y: (p.homeY + Math.cos(field.time * 0.29 + p.phase * 1.4) * DRIFT) * seen.scale,
    };
    const held = drawnIn(home, field.centre, field.time);
    let ax = ((home.x + (held.x - home.x) * field.presence) / seen.scale - p.x) * SPRING;
    let ay = ((home.y + (held.y - home.y) * field.presence) / seen.scale - p.y) * SPRING;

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

/** How strongly the pointer holds what is seen at this place: 1 up to the core, 0 from the reach on. */
export function hold(field: Field, seen: Point): number {
  const distance = Math.hypot(seen.x - field.centre.x, seen.y - field.centre.y);
  const t = Math.min(1, Math.max(0, (REACH - distance) / (REACH - CORE)));
  return t * t * (3 - 2 * t) * field.presence;
}

/** The way from a dot to the pointer: the only direction it stretches in. */
export function toCentre(field: Field, seen: Point): Point {
  const dx = field.centre.x - seen.x;
  const dy = field.centre.y - seen.y;
  const distance = Math.hypot(dx, dy) || 1;
  return { x: dx / distance, y: dy / distance };
}

export interface Dot {
  width: number;
  /** Length of the tail that the pull draws out; 0 is a round dot. */
  stretch: number;
  alpha: number;
}

/** What is read in front of the drawing: a block in the middle, or a column from top to bottom. */
export type Reading = "block" | "column";

const FAINTEST = 0.12;
/** Half of `chat-column` in index.css. */
const COLUMN_HALF_WIDTH = 368;

/** Strength of the drawing: faint behind the words, full a short way outside them. */
export function veil(seen: Point, size: Size, reading: Reading): number {
  if (reading === "column") return Math.min(1, Math.max(FAINTEST, (Math.abs(seen.x) - COLUMN_HALF_WIDTH) / 60));
  const halfWidth = Math.min(420, size.width / 2);
  const halfHeight = 190;
  const reach = Math.hypot(seen.x / halfWidth, seen.y / halfHeight);
  return Math.min(1, Math.max(FAINTEST, (reach - 0.8) / 0.55));
}

/** Near dots are large and solid, far ones small and faint; the pointer brings them out and draws a tail from them. */
export function dot(scale: number, held = 0): Dot {
  const near = (scale - perspective(DEPTH)) / (1 - perspective(DEPTH));
  const width = (1.6 + near * 2.4) * (1 + held * 0.25);
  return { width, stretch: width * held * TAIL, alpha: Math.min(1, 0.3 + near * 0.55 + held * 0.25) };
}
