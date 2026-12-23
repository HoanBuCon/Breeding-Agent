import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ThemeProvider } from "./ThemeProvider";
import { ThemeToggle } from "./ThemeToggle";
import { THEME_STORAGE_KEY } from "@/lib/theme";

function stubSystemTheme(prefersDark: boolean) {
  const listeners = new Set<(event: MediaQueryListEvent) => void>();
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: prefersDark,
    media: query,
    addEventListener: (_: string, listener: (event: MediaQueryListEvent) => void) => listeners.add(listener),
    removeEventListener: (_: string, listener: (event: MediaQueryListEvent) => void) => listeners.delete(listener),
  }));
  return {
    change: (matches: boolean) => listeners.forEach((listener) => listener({ matches } as MediaQueryListEvent)),
  };
}

beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.className = "";
});

afterEach(() => vi.unstubAllGlobals());

async function chooseMode(label: string) {
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Chế độ hiển thị" }));
  await user.click(await screen.findByRole("menuitemradio", { name: label }));
}

const renderToggle = () =>
  render(
    <ThemeProvider>
      <TooltipProvider>
        <ThemeToggle />
      </TooltipProvider>
    </ThemeProvider>,
  );

describe("theme switching", () => {
  it("offers light, dark and follow-system", async () => {
    stubSystemTheme(false);
    renderToggle();
    await userEvent.setup().click(screen.getByRole("button", { name: "Chế độ hiển thị" }));
    expect((await screen.findAllByRole("menuitemradio")).map((item) => item.textContent)).toEqual([
      "Sáng",
      "Tối",
      "Theo hệ thống",
    ]);
  });

  it("starts from the system preference and marks it as chosen", async () => {
    stubSystemTheme(true);
    renderToggle();
    expect(document.documentElement).toHaveClass("dark");
    await userEvent.setup().click(screen.getByRole("button", { name: "Chế độ hiển thị" }));
    expect(await screen.findByRole("menuitemradio", { name: "Theo hệ thống" })).toBeChecked();
  });

  it("switches to dark, remembers it and sets color-scheme", async () => {
    stubSystemTheme(false);
    renderToggle();
    await chooseMode("Tối");
    expect(document.documentElement).toHaveClass("dark");
    expect(document.documentElement.style.colorScheme).toBe("dark");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
  });

  it("keeps an explicit light choice when the system is dark", async () => {
    stubSystemTheme(true);
    renderToggle();
    await chooseMode("Sáng");
    expect(document.documentElement).not.toHaveClass("dark");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
  });

  it("follows a change of the system preference while in system mode", () => {
    const system = stubSystemTheme(false);
    renderToggle();
    expect(document.documentElement).not.toHaveClass("dark");
    system.change(true);
    return vi.waitFor(() => expect(document.documentElement).toHaveClass("dark"));
  });

  it("restores the stored mode on the next visit", () => {
    stubSystemTheme(false);
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
    renderToggle();
    expect(document.documentElement).toHaveClass("dark");
  });
});
