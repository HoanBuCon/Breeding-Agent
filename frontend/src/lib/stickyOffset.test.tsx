import { render } from "@testing-library/react";
import { useRef } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useStickyScrollPadding } from "./stickyOffset";

function Probe() {
  const element = useRef<HTMLElement>(null);
  useStickyScrollPadding(element);
  return <header ref={element}>x</header>;
}

let resize: () => void = () => undefined;

function stubBrowser(position: string, height: number) {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(callback: () => void) {
        resize = callback;
      }
      observe() {}
      disconnect() {}
    },
  );
  vi.spyOn(window, "getComputedStyle").mockReturnValue({ position } as CSSStyleDeclaration);
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(height);
}

afterEach(() => {
  vi.restoreAllMocks();
  document.documentElement.style.scrollPaddingTop = "";
});

describe("useStickyScrollPadding", () => {
  it("adds the height of a sticky header to the scroll padding, follows its height, and gives it back", () => {
    stubBrowser("sticky", 96);
    const { unmount } = render(<Probe />);
    expect(document.documentElement.style.scrollPaddingTop).toBe("calc(var(--header-height) + 96px)");
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(120);
    resize();
    expect(document.documentElement.style.scrollPaddingTop).toBe("calc(var(--header-height) + 120px)");
    unmount();
    expect(document.documentElement.style.scrollPaddingTop).toBe("");
  });

  it("leaves the padding alone while the header is not sticky, as on a narrow screen", () => {
    stubBrowser("static", 96);
    render(<Probe />);
    expect(document.documentElement.style.scrollPaddingTop).toBe("");
  });
});
