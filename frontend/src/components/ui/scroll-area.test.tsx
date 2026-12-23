import { fireEvent, render, screen } from "@testing-library/react";
import { createRef } from "react";
import { describe, expect, it, vi } from "vitest";
import { ScrollArea } from "./scroll-area";

describe("ScrollArea", () => {
  it.each([
    ["sm", "8px"],
    ["md", "12px"],
    ["lg", "16px"],
    [10, "10px"],
  ] as const)("gives size %s a track of %s", (size, width) => {
    render(<ScrollArea size={size}>nội dung</ScrollArea>);
    expect(screen.getByText("nội dung").style.getPropertyValue("--scrollbar-size")).toBe(width);
  });

  it.each([
    ["vertical", "overflow-y-auto"],
    ["horizontal", "overflow-x-auto"],
    ["both", "overflow-auto"],
  ] as const)("scrolls %s", (orientation, expected) => {
    render(<ScrollArea orientation={orientation}>nội dung</ScrollArea>);
    expect(screen.getByText("nội dung")).toHaveClass(expected);
  });

  it("is the element asked for and passes ref, props and style through", () => {
    const ref = createRef<HTMLUListElement>();
    const scrolled = vi.fn();
    render(
      <ScrollArea
        as="ul"
        ref={ref}
        aria-label="Danh sách"
        tabIndex={0}
        onScroll={scrolled}
        style={{ maxHeight: "10rem" }}
      >
        <li>một</li>
      </ScrollArea>,
    );
    const list = screen.getByRole("list", { name: "Danh sách" });
    expect(ref.current).toBe(list);
    expect(list).toHaveAttribute("tabindex", "0");
    expect(list.style.maxHeight).toBe("10rem");
    expect(list.style.getPropertyValue("--scrollbar-size")).toBe("12px");
    fireEvent.scroll(list);
    expect(scrolled).toHaveBeenCalledOnce();
  });
});
