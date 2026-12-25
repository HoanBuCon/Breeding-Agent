import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { conversation, deskSummary, messagePage, ticketPage } from "./fixtures";
import { apiError, employee, mockBackend, NEVER_ENDING, renderApp, router, staff, type Handler } from "./harness";

const ASK = "Mô tả vấn đề hoặc yêu cầu";
const HEADING = "Bạn đang cần IT giúp việc gì?";
const PRIVATE_WORDS = "Máy in tầng 3 không in được, mã nhân viên NV0001";

function backend(extra: Record<string, Handler> = {}) {
  return mockBackend({
    "GET /api/auth/me": () => employee,
    "GET /api/tickets": () => ticketPage([]),
    "GET /api/conversations": () => [],
    "POST /api/conversations": () => conversation({ public_id: "c9" }),
    "GET /api/conversations/c9": () => conversation({ public_id: "c9" }),
    "GET /api/conversations/c9/messages": () => messagePage([]),
    "GET /api/conversations/c9/events": NEVER_ENDING,
    "POST /api/conversations/c9/messages": () => ({ reply: "Tôi đã nhận.", ui_action: null }),
    ...extra,
  });
}

type Calls = ReturnType<typeof mockBackend>["calls"];
const sent = (calls: Calls) =>
  calls.filter((call) => call.method === "POST" && call.path === "/api/conversations/c9/messages");
const opened = (calls: Calls) => calls.filter((call) => call.method === "POST" && call.path === "/api/conversations");
const paths = (calls: Calls) => [...new Set(calls.map((call) => call.path))].sort();

describe("asking from the home page", () => {
  it.each([false, true])(
    "opens one conversation and sends the words once, outside the address (StrictMode %s)",
    async (strict) => {
      const { calls } = backend();
      const user = userEvent.setup();
      renderApp("/", { strict });
      await user.type(await screen.findByRole("textbox", { name: ASK }), `${PRIVATE_WORDS}{Enter}`);

      await waitFor(() => expect(sent(calls)).toHaveLength(1));
      await screen.findByLabelText("Tin nhắn");
      expect(sent(calls)[0]?.body).toEqual({ text: PRIVATE_WORDS });
      expect(opened(calls)).toHaveLength(1);
      expect(router.location.pathname).toBe("/chat/c9");
      expect(router.location.search + router.location.hash).toBe("");
      // Nothing is left in history for a reload or the back and forward buttons to send again.
      await waitFor(() => expect(router.location.state).toBeNull());
    },
  );

  it("does not send again after going back and forward", async () => {
    const { calls } = backend();
    const user = userEvent.setup();
    renderApp("/");
    await user.type(await screen.findByRole("textbox", { name: ASK }), `${PRIVATE_WORDS}{Enter}`);
    await waitFor(() => expect(sent(calls)).toHaveLength(1));

    await act(async () => void router.navigate(-1));
    expect(await screen.findByRole("heading", { level: 1, name: HEADING })).toBeInTheDocument();
    await act(async () => void router.navigate(1));
    await screen.findByLabelText("Tin nhắn");
    expect(sent(calls)).toHaveLength(1);
    expect(opened(calls)).toHaveLength(1);
  });
});

describe("what the home page shows to whom", () => {
  const summary = () => screen.queryByRole("list", { name: "Việc đang chờ" });
  const links = () =>
    within(summary()!)
      .getAllByRole("link")
      .map((link) => [link.textContent, link.getAttribute("href")]);

  it("asks nothing that needs a session for a visitor", async () => {
    const { calls } = backend({ "GET /api/auth/me": () => apiError(401, "not_authenticated", "Cần đăng nhập") });
    renderApp("/");
    expect(await within(await screen.findByRole("main")).findByRole("link", { name: "Đăng nhập" })).toHaveAttribute(
      "href",
      "/login",
    );
    expect(screen.getByRole("textbox", { name: ASK })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Xin quyền thư mục" })).toBeNull();
    expect(summary()).toBeNull();
    expect(paths(calls).filter((path) => path !== "/api/health")).toEqual(["/api/auth/me"]);
    expect(document.title).toBe("Trang chủ · Agent 67");
  });

  it("adds the whole queue for IT staff and the waiting decisions for an approver", async () => {
    backend({
      "GET /api/auth/me": () => ({ ...staff, pending_approvals: 2 }),
      "GET /api/desk/tickets": () => ({ items: [deskSummary()], total: 4 }),
    });
    renderApp("/");
    await screen.findByRole("link", { name: "4 ticket chờ IT xử lý" });
    expect(links()).toEqual([
      ["2 yêu cầu chờ duyệt", "/approvals"],
      ["4 ticket chờ IT xử lý", "/desk"],
    ]);
  });
});

describe("after signing in", () => {
  function signInBackend() {
    let signedIn = false;
    return backend({
      "GET /api/auth/me": () => (signedIn ? employee : apiError(401, "not_authenticated", "Cần đăng nhập")),
      "POST /api/auth/login": () => {
        signedIn = true;
        return employee;
      },
    });
  }

  async function signIn() {
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Tên đăng nhập"), "nv0001");
    await user.type(screen.getByLabelText("Mật khẩu"), "mat-khau-thu-nghiem");
    await user.click(screen.getByRole("button", { name: "Đăng nhập" }));
  }

  it("goes back to the page that asked for the sign-in", async () => {
    signInBackend();
    renderApp("/tickets");
    await signIn();
    await waitFor(() => expect(router.location.pathname).toBe("/tickets"));
    expect(await screen.findByRole("heading", { level: 1, name: "Ticket" })).toBeInTheDocument();
  });
});
