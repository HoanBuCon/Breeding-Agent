import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mockBackend, renderApp, staff } from "./harness";

// A lazy page is fetched once per module instance, so each case opens a page no other case opened.
describe("a page loaded on first visit", () => {
  it("says it is loading, inside the app shell", async () => {
    mockBackend({ "GET /api/auth/me": () => staff });
    renderApp("/desk");
    const loading = await screen.findByText("Đang tải trang...");
    expect(loading).toHaveAttribute("role", "status");
    expect(within(screen.getByRole("main")).getByText("Đang tải trang...")).toBe(loading);
    expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
  });

  it("says it is loading on the phone simulator, which has no shell", async () => {
    mockBackend({});
    renderApp("/phone/abc");
    expect(screen.getByRole("status")).toHaveTextContent("Đang tải trang...");
  });
});
