import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { contrastRatio } from "@/test/contrast";

const css = readFileSync(join(import.meta.dirname, "../index.css"), "utf8");

function tokensOf(selector: ":root" | "\\.dark"): Record<string, string> {
  const block = css.match(new RegExp(`^${selector}\\s*\\{([^}]*)\\}`, "m"));
  if (!block) throw new Error(`index.css has no ${selector} block`);
  return Object.fromEntries([...block[1]!.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)].map((m) => [m[1]!, m[2]!]));
}

const TEXT = 4.5;
const UI = 3;

const PAIRS: [foreground: string, backgrounds: string, minimum: number][] = [
  ["foreground", "background card chrome muted accent selected field popover secondary secondary-hover", TEXT],
  ["secondary-foreground", "background card chrome muted accent selected field", TEXT],
  ["muted-foreground", "background card chrome muted accent selected field popover surface-raised", TEXT],
  ["border-strong", "background card chrome muted popover field", UI],
  ["input", "background card chrome muted popover field", UI],
  ["ring", "background card chrome muted popover field", UI],
  ["primary", "background card chrome", TEXT],
  ["primary-foreground", "primary primary-hover", TEXT],
  ["destructive-foreground", "destructive destructive-hover", TEXT],
  ["brand-foreground", "brand", TEXT],
  ["success", "success-subtle background card", TEXT],
  ["warning", "warning-subtle background card", TEXT],
  ["destructive", "destructive-subtle background card", TEXT],
  ["info", "info-subtle background card", TEXT],
];

describe("theme colors", () => {
  it.each([
    ["light", ":root"],
    ["dark", "\\.dark"],
  ] as const)("keep text and controls readable in the %s theme", (_mode, selector) => {
    const tokens = tokensOf(selector);
    const unreadable = PAIRS.flatMap(([foreground, backgrounds, minimum]) =>
      backgrounds
        .split(" ")
        .filter((background) => {
          const front = tokens[foreground];
          const back = tokens[background];
          return !front || !back || contrastRatio(front, back) < minimum;
        })
        .map((background) => `${foreground} on ${background}`),
    );
    expect(unreadable).toEqual([]);
  });
});
