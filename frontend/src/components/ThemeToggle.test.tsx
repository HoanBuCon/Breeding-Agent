import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ThemeProvider } from "./ThemeProvider";
import { ThemeToggle } from "./ThemeToggle";

const renderToggle = () =>
  render(
    <ThemeProvider>
      <TooltipProvider>
        <ThemeToggle />
      </TooltipProvider>
    </ThemeProvider>,
  );

describe("theme switching", () => {
  it("switches to dark and keeps it on the next visit", async () => {
    window.localStorage.clear();
    const user = userEvent.setup();
    const first = renderToggle();
    await user.click(screen.getByRole("button", { name: "Chế độ hiển thị" }));
    await user.click(await screen.findByRole("menuitemradio", { name: "Tối" }));
    expect(document.documentElement).toHaveClass("dark");

    first.unmount();
    document.documentElement.className = "";
    renderToggle();
    expect(document.documentElement).toHaveClass("dark");
  });
});
