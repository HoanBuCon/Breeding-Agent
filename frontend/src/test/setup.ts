import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { matchMediaAt } from "./viewport";

// The first test of a lazy page also waits for its module, over a second on a busy machine.
configure({ asyncUtilTimeout: 4000 });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

// The laptop screen of UI_DESIGN; jsdom itself answers for 1024 px. A test for another width stubs `matchMedia`.
if (typeof window !== "undefined") window.matchMedia = matchMediaAt(1366);

// jsdom draws nothing; a null context is what a browser without canvas gives.
if (typeof HTMLCanvasElement !== "undefined") HTMLCanvasElement.prototype.getContext = () => null;
