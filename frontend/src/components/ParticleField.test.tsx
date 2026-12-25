import { render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ParticleField } from "./ParticleField";
import { ThemeProvider } from "./ThemeProvider";

const context = () => ({
  clearRect: vi.fn(),
  setTransform: vi.fn(),
  beginPath: vi.fn(),
  arc: vi.fn(),
  bezierCurveTo: vi.fn(),
  fill: vi.fn(),
});

function canvasGives(value: unknown) {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(value as never);
}

function preferReducedMotion(reduce: boolean) {
  vi.stubGlobal("matchMedia", () => ({ matches: reduce, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("the particle field", () => {
  it("draws one still frame and follows nothing for people who ask for less motion", () => {
    const drawn = context();
    canvasGives(drawn);
    preferReducedMotion(true);
    const request = vi.spyOn(window, "requestAnimationFrame");
    const listen = vi.spyOn(window, "addEventListener");
    render(<ParticleField reading="block" />, { wrapper: ThemeProvider });
    expect(drawn.fill).toHaveBeenCalled();
    expect(request).not.toHaveBeenCalled();
    expect(listen.mock.calls.map(([type]) => type)).not.toContain("pointermove");
  });

  it("animates, stops while the tab is hidden and lets go of everything when it leaves", () => {
    canvasGives(context());
    preferReducedMotion(false);
    const request = vi.spyOn(window, "requestAnimationFrame").mockReturnValue(5);
    const cancel = vi.spyOn(window, "cancelAnimationFrame");
    const listen = vi.spyOn(window, "addEventListener");
    const forget = vi.spyOn(window, "removeEventListener");
    const view = render(<ParticleField reading="block" />, { wrapper: ThemeProvider });
    expect(request).toHaveBeenCalledTimes(1);

    const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true);
    document.dispatchEvent(new Event("visibilitychange"));
    expect(cancel).toHaveBeenLastCalledWith(5);
    expect(request).toHaveBeenCalledTimes(1);
    hidden.mockReturnValue(false);
    document.dispatchEvent(new Event("visibilitychange"));
    expect(request).toHaveBeenCalledTimes(2);

    cancel.mockClear();
    view.unmount();
    expect(cancel).toHaveBeenCalledWith(5);
    const followed = listen.mock.calls.filter(([type]) => type.startsWith("pointer"));
    expect(followed).not.toHaveLength(0);
    for (const [type, listener] of followed) expect(forget).toHaveBeenCalledWith(type, listener);
  });

  it("is not drawn once the person has turned it off", () => {
    window.localStorage.setItem("particles", "off");
    const view = render(<ParticleField reading="column" />, { wrapper: ThemeProvider });
    expect(view.container.querySelector("canvas")).toBeNull();
    window.localStorage.clear();
  });
});
