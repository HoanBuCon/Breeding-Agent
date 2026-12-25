export type ThemeMode = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

export const THEME_STORAGE_KEY = "theme-mode";
export const PARTICLES_STORAGE_KEY = "particles";

/** The moving background is on until the person turns it off. */
export function readParticles(storage: Pick<Storage, "getItem">): boolean {
  try {
    return storage.getItem(PARTICLES_STORAGE_KEY) !== "off";
  } catch {
    return true;
  }
}

export const THEME_COLOR: Record<ResolvedTheme, string> = { light: "#FFFFFF", dark: "#1C1C1C" };

export function isThemeMode(value: unknown): value is ThemeMode {
  return value === "light" || value === "dark" || value === "system";
}

export function resolveTheme(mode: ThemeMode, systemPrefersDark: boolean): ResolvedTheme {
  if (mode === "system") return systemPrefersDark ? "dark" : "light";
  return mode;
}

export function readStoredMode(storage: Pick<Storage, "getItem">): ThemeMode {
  try {
    const stored = storage.getItem(THEME_STORAGE_KEY);
    return isThemeMode(stored) ? stored : "system";
  } catch {
    return "system";
  }
}

export function applyTheme(theme: ResolvedTheme, root: HTMLElement = document.documentElement): void {
  root.classList.toggle("dark", theme === "dark");
  root.style.colorScheme = theme;
  root.ownerDocument.querySelector('meta[name="theme-color"]')?.setAttribute("content", THEME_COLOR[theme]);
}
