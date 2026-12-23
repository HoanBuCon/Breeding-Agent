import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const fontCss = readFileSync(
  join(import.meta.dirname, "../../node_modules/@fontsource-variable/inter/index.css"),
  "utf8",
);
const appCss = readFileSync(join(import.meta.dirname, "../index.css"), "utf8");

describe("self-hosted Inter", () => {
  it("is loaded from the package, not from a remote host", () => {
    expect(appCss).toContain('@import "@fontsource-variable/inter";');
    expect(fontCss).not.toMatch(/url\(\s*["']?https?:/);
  });

  it("ships the Vietnamese subset needed for stacked diacritics", () => {
    expect(fontCss).toMatch(/inter-vietnamese-wght-normal\.woff2/);
  });

  it("is registered under the family name the theme uses", () => {
    expect(fontCss).toContain("font-family: 'Inter Variable'");
    expect(appCss).toContain('"Inter Variable"');
  });
});
