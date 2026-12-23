import { render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ParticleField } from "./ParticleField";

const context = () => ({
  clearRect: vi.fn(),
  setTransform: vi.fn(),
  beginPath: vi.fn(),
  moveTo: vi.fn(),
  lineTo: vi.fn(),
  stroke: vi.fn(),
});

function canvasGives(value: unknown) {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(value as never);
}

function preferReducedMotion(reduce: boolean) {
  vi.stubGlobal("matchMedia", () => ({ matches: reduce }));
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("the particle field", () => {
  it("is hidden from assistive technology and does without a canvas context", () => {
    canvasGives(null);
    const request = vi.spyOn(window, "requestAnimationFrame");
    const { container } = render(<ParticleField />);
    expect(container.querySelector("canvas")).toHaveAttribute("aria-hidden", "true");
    expect(request).not.toHaveBeenCalled();
  });

  it("draws one still frame and follows nothing for people who ask for less motion", () => {
    const drawn = context();
    canvasGives(drawn);
    preferReducedMotion(true);
    const request = vi.spyOn(window, "requestAnimationFrame");
    const listen = vi.spyOn(window, "addEventListener");
    render(<ParticleField />);
    expect(drawn.stroke).toHaveBeenCalled();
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
    const view = render(<ParticleField />);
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
});
