import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { THEME_STORAGE_KEY } from "./theme";

const pageHtml = readFileSync(join(import.meta.dirname, "../../index.html"), "utf8");

describe("inline script in index.html (runs before React)", () => {
  it("applies the stored mode, or else the system one, before the first paint", () => {
    document.head.innerHTML = '<meta name="theme-color" content="#000000" />';
    const script = new Function(pageHtml.match(/<script>([\s\S]*?)<\/script>/)![1]!);
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("dark"), media: query }));
    window.localStorage.setItem(THEME_STORAGE_KEY, "light");
    script();
    expect(document.documentElement).not.toHaveClass("dark");
    window.localStorage.clear();
    script();
    expect(document.documentElement).toHaveClass("dark");
  });
});
