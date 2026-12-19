import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiError, mockBackend, renderApp } from "./harness";

const bannerHeight = () => document.documentElement.style.getPropertyValue("--banner-height");

describe("room for the system banner", () => {
  beforeEach(() => {
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(37);
  });
  afterEach(() => vi.restoreAllMocks());

  const backend = (demo_mode: boolean) =>
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/conversations": () => [],
      "GET /api/health": () => ({ status: "ok", demo_mode }),
    });

  it("publishes the height of a shown banner and takes it back with the banner", async () => {
    backend(true);
    const view = renderApp("/login");
    await screen.findByText(/Chế độ demo: dữ liệu/);
    expect(bannerHeight()).toBe("37px");
    view.unmount();
    expect(bannerHeight()).toBe("");
  });

  it("keeps it across a page change", async () => {
    backend(true);
    renderApp("/login");
    await screen.findByText(/Chế độ demo: dữ liệu/);
    await userEvent.setup().click(screen.getByRole("link", { name: "Chat với IT" }));
    await waitFor(() => expect(screen.queryByLabelText("Mật khẩu")).toBeNull());
    expect(await screen.findByText(/Chế độ demo: dữ liệu/)).toBeInTheDocument();
    expect(bannerHeight()).toBe("37px");
  });

  it("reserves nothing without a banner", async () => {
    backend(false);
    renderApp("/login");
    await screen.findByLabelText("Mật khẩu");
    expect(bannerHeight()).toBe("");
  });
});
