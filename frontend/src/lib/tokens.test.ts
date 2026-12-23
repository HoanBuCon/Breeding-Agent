import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { contrastRatio } from "@/test/contrast";
import { THEME_COLOR } from "./theme";

const css = readFileSync(join(import.meta.dirname, "../index.css"), "utf8");

function tokensOf(selector: string): Record<string, string> {
  const block = css.match(new RegExp(`^${selector.replace(/[.[\]"=]/g, "\\$&")}\\s*\\{([^}]*)\\}`, "m"));
  if (!block) throw new Error(`index.css has no ${selector} block`);
  return Object.fromEntries([...block[1]!.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)].map((m) => [m[1]!, m[2]!]));
}

const modes = { light: tokensOf(":root"), dark: tokensOf(".dark") } as const;

const TEXT = 4.5;
const UI = 3;

const SURFACES = ["background", "card", "chrome", "muted", "accent", "popover", "surface-raised", "selected", "field"];
const TEXT_SURFACES = [
  "background",
  "card",
  "chrome",
  "muted",
  "accent",
  "selected",
  "field",
  "field-hover",
  "field-focus",
  "field-focus-on-chrome",
];
const STATUS_ROLES = ["success", "warning", "destructive", "info"];

type Pair = [foreground: string, background: string, minimum: number];

const pairs: Pair[] = [
  ...TEXT_SURFACES.flatMap((surface): Pair[] => [
    ["foreground", surface, TEXT],
    ["secondary-foreground", surface, TEXT],
    ["muted-foreground", surface, TEXT],
  ]),
  ...SURFACES.flatMap((surface): Pair[] => [
    ["border-strong", surface, UI],
    ["input", surface, UI],
    ["ring", surface, UI],
  ]),
  ["foreground", "secondary", TEXT],
  ["foreground", "secondary-hover", TEXT],
  ["background", "foreground", TEXT],
  ["foreground", "popover", TEXT],
  ["muted-foreground", "popover", TEXT],
  ["muted-foreground", "surface-raised", TEXT],
  ["foreground", "selected", TEXT],
  ["primary", "background", TEXT],
  ["primary", "card", TEXT],
  ["primary", "chrome", TEXT],
  ["brand-foreground", "brand", TEXT],
  ["primary-foreground", "primary", TEXT],
  ["primary-foreground", "primary-hover", TEXT],
  ["destructive-foreground", "destructive", TEXT],
  ["destructive-foreground", "destructive-hover", TEXT],
  ...STATUS_ROLES.flatMap((role): Pair[] => [
    [role, `${role}-subtle`, TEXT],
    [role, "background", TEXT],
    [role, "card", TEXT],
  ]),
];

describe.each(Object.keys(modes) as (keyof typeof modes)[])("%s theme contrast", (mode) => {
  const tokens = modes[mode];

  it.each(pairs)("%s on %s reaches the minimum ratio", (foreground, background, minimum) => {
    const front = tokens[foreground];
    const back = tokens[background];
    expect(front, `token ${foreground}`).toBeDefined();
    expect(back, `token ${background}`).toBeDefined();
    expect(contrastRatio(front!, back!)).toBeGreaterThanOrEqual(minimum);
  });

  it("keeps the browser theme-color equal to the app background", () => {
    expect(THEME_COLOR[mode].toLowerCase()).toBe(tokens.background);
  });

  it("uses neutral greys for surfaces, lines and text", () => {
    // Everything but the brand yellow and the three status colours, primary, selection and focus included.
    const coloured = /^(brand$|success|warning|destructive)/;
    const greys = Object.keys(tokens).filter((name) => !coloured.test(name));
    expect(greys).toEqual(
      expect.arrayContaining(["primary", "primary-hover", "selected", "ring", "info", "info-subtle"]),
    );
    for (const name of greys) {
      const hex = tokens[name]!;
      expect(new Set([hex.slice(1, 3), hex.slice(3, 5), hex.slice(5, 7)]).size, `token ${name} ${hex}`).toBe(1);
    }
  });

  it("never uses pure black as a surface", () => {
    for (const name of ["background", "card", "chrome", "muted", "popover", "surface-raised"]) {
      expect(tokens[name]).not.toBe("#000000");
    }
  });
});

describe("theme token sets", () => {
  it("define the same token names in both modes", () => {
    expect(Object.keys(modes.dark).sort()).toEqual(Object.keys(modes.light).sort());
  });
});

describe("height of a full page", () => {
  it("leaves room for the header and the banner, and for the bottom bar where there is one", () => {
    expect(css).toMatch(
      /:root\s*\{[^}]*--page-height:\s*calc\(100dvh - var\(--header-height\) - var\(--banner-height\)\);/,
    );
    expect(css).toMatch(
      /\[data-bottom-nav\]\s*\{\s*--page-height:\s*calc\(100dvh - var\(--header-height\) - var\(--banner-height\) - var\(--bottom-nav-height\)\);/,
    );
  });
});
