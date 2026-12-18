import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { applyTheme, readStoredMode, resolveTheme, THEME_COLOR, THEME_STORAGE_KEY } from "./theme";

const pageHtml = readFileSync(join(import.meta.dirname, "../../index.html"), "utf8");

function stubSystemTheme(prefersDark: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: prefersDark && query.includes("dark"), media: query }));
}

function runInlineScript() {
  const source = pageHtml.match(/<script>([\s\S]*?)<\/script>/)![1]!;
  new Function(source)();
}

beforeEach(() => {
  document.head.innerHTML = '<meta name="theme-color" content="#F6F7F9" />';
  document.documentElement.className = "";
  document.documentElement.style.colorScheme = "";
  window.localStorage.clear();
});

afterEach(() => vi.unstubAllGlobals());

describe("resolveTheme", () => {
  it.each([
    ["light", true, "light"],
    ["dark", false, "dark"],
    ["system", true, "dark"],
    ["system", false, "light"],
  ] as const)("mode %s with system dark=%s gives %s", (mode, systemDark, expected) => {
    expect(resolveTheme(mode, systemDark)).toBe(expected);
  });
});

describe("readStoredMode", () => {
  it("falls back to system for a missing or unknown value", () => {
    expect(readStoredMode(window.localStorage)).toBe("system");
    window.localStorage.setItem(THEME_STORAGE_KEY, "purple");
    expect(readStoredMode(window.localStorage)).toBe("system");
  });

  it("returns a stored mode", () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
    expect(readStoredMode(window.localStorage)).toBe("dark");
  });

  it("falls back to system when storage throws", () => {
    const blocked = {
      getItem: () => {
        throw new Error("blocked");
      },
    };
    expect(readStoredMode(blocked)).toBe("system");
  });
});

describe("applyTheme", () => {
  it("sets the class, color-scheme and theme-color for dark and clears them for light", () => {
    applyTheme("dark");
    expect(document.documentElement).toHaveClass("dark");
    expect(document.documentElement.style.colorScheme).toBe("dark");
    expect(document.querySelector('meta[name="theme-color"]')).toHaveAttribute("content", THEME_COLOR.dark);

    applyTheme("light");
    expect(document.documentElement).not.toHaveClass("dark");
    expect(document.documentElement.style.colorScheme).toBe("light");
    expect(document.querySelector('meta[name="theme-color"]')).toHaveAttribute("content", THEME_COLOR.light);
  });
});

describe("inline script in index.html (runs before React)", () => {
  it("applies the stored dark mode with its colors", () => {
    stubSystemTheme(false);
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
    runInlineScript();
    expect(document.documentElement).toHaveClass("dark");
    expect(document.documentElement.style.colorScheme).toBe("dark");
    expect(document.querySelector('meta[name="theme-color"]')).toHaveAttribute("content", THEME_COLOR.dark);
  });

  it("keeps light when the stored mode is light even if the system is dark", () => {
    stubSystemTheme(true);
    window.localStorage.setItem(THEME_STORAGE_KEY, "light");
    runInlineScript();
    expect(document.documentElement).not.toHaveClass("dark");
  });

  it.each([
    [true, true],
    [false, false],
  ])("follows the system when nothing is stored (system dark=%s)", (systemDark, expectDark) => {
    stubSystemTheme(systemDark);
    runInlineScript();
    expect(document.documentElement.classList.contains("dark")).toBe(expectDark);
  });

  it("falls back to light when the browser has no matchMedia", () => {
    vi.stubGlobal("matchMedia", undefined);
    expect(runInlineScript).not.toThrow();
    expect(document.documentElement).not.toHaveClass("dark");
  });

  it("declares both color schemes for native controls", () => {
    expect(pageHtml).toContain('<meta name="color-scheme" content="light dark" />');
  });
});
