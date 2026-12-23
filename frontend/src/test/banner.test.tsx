import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { messagePage, ticketPage } from "./fixtures";
import { apiError, employee, mockBackend, renderApp } from "./harness";

const bannerHeight = () => document.documentElement.style.getPropertyValue("--banner-height");

describe("room for the system banner", () => {
  beforeEach(() => {
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(37);
  });
  afterEach(() => vi.restoreAllMocks());

  const chat = () =>
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/conversations": () => [],
      "GET /api/conversations/c1": () => ({
        public_id: "c1",
        status: "active",
        identity_level: "session",
        started_at: "2026-12-16T08:00:00Z",
        awaiting_otp: false,
        last_event_id: 0,
        first_unreported_event_id: null,
      }),
      "GET /api/conversations/c1/messages": () => messagePage([]),
      "GET /api/conversations/c1/events": () => apiError(404, "not_found", "x"),
      "GET /api/tickets": () => ticketPage([]),
    });

  it("publishes the height of a shown banner and takes it back with the banner", async () => {
    chat();
    const view = renderApp("/chat/c1");
    await screen.findByText(/Mất kết nối cập nhật trực tiếp/);
    expect(bannerHeight()).toBe("37px");
    view.unmount();
    expect(bannerHeight()).toBe("");
  });

  it("takes the room back when the chat is left", async () => {
    chat();
    renderApp("/chat/c1");
    await screen.findByText(/Mất kết nối cập nhật trực tiếp/);
    await userEvent.setup().click(screen.getByRole("link", { name: "Ticket" }));
    await waitFor(() => expect(screen.queryByText(/Mất kết nối cập nhật trực tiếp/)).toBeNull());
    expect(bannerHeight()).toBe("");
  });

  it("reserves nothing without a banner", async () => {
    mockBackend({ "GET /api/auth/me": () => apiError(401, "not_authenticated", "x") });
    renderApp("/login");
    await screen.findByLabelText("Mật khẩu");
    expect(bannerHeight()).toBe("");
  });
});
