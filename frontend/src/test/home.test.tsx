import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { deskSummary, messagePage, myTicket, ticketPage } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, router, staff, type Handler } from "./harness";

const ASK = "Mô tả vấn đề hoặc yêu cầu";
const HEADING = "Bạn đang cần IT giúp việc gì?";
const PRIVATE_WORDS = "Máy in tầng 3 không in được, mã nhân viên NV0001";

const NEVER_ENDING: Handler = () => new Response(new ReadableStream(), { status: 200 });
const conversation = {
  public_id: "c9",
  status: "active",
  identity_level: "unverified",
  started_at: "2026-12-16T08:00:00Z",
  awaiting_otp: false,
  last_event_id: 0,
  first_unreported_event_id: null,
};

function backend(extra: Record<string, Handler> = {}) {
  return mockBackend({
    "GET /api/auth/me": () => employee,
    "GET /api/tickets": () => ticketPage([]),
    "GET /api/conversations": () => [],
    "POST /api/conversations": () => conversation,
    "GET /api/conversations/c9": () => conversation,
    "GET /api/conversations/c9/messages": () => messagePage([]),
    "GET /api/conversations/c9/events": NEVER_ENDING,
    "POST /api/conversations/c9/messages": () => ({ reply: "Tôi đã nhận.", ui_action: null }),
    ...extra,
  });
}

type Calls = ReturnType<typeof mockBackend>["calls"];
const sent = (calls: Calls) => calls.filter((call) => call.method === "POST" && call.path === "/api/conversations/c9/messages");
const opened = (calls: Calls) => calls.filter((call) => call.method === "POST" && call.path === "/api/conversations");
const paths = (calls: Calls) => [...new Set(calls.map((call) => call.path))].sort();

describe("asking from the home page", () => {
  it.each([false, true])("opens one conversation and sends the words once, outside the address (StrictMode %s)", async (strict) => {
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
  });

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

  it("sends the words it was handed once even when effects run twice", async () => {
    const { calls } = backend();
    renderApp({ pathname: "/chat/c9", state: { firstMessage: PRIVATE_WORDS } }, { strict: true });
    await waitFor(() => expect(sent(calls)).toHaveLength(1));
    await waitFor(() => expect(router.location.state).toBeNull());
    expect(sent(calls)).toHaveLength(1);
  });

  // With the history already cached the page is ready on its first render, which StrictMode runs twice.
  it("sends once when the history is already loaded as the page opens", async () => {
    const { calls } = backend();
    renderApp("/chat/c9", { strict: true });
    await screen.findByLabelText("Tin nhắn");
    await waitFor(() => expect(calls.filter((call) => call.path === "/api/conversations/c9/messages")).not.toHaveLength(0));
    await act(async () => void router.navigate("/"));
    await screen.findByRole("heading", { level: 1, name: HEADING });
    await act(async () => void router.navigate("/chat/c9", { state: { firstMessage: PRIVATE_WORDS } }));
    await waitFor(() => expect(router.location.state).toBeNull());
    expect(sent(calls)).toHaveLength(1);
  });

  it("does not send into a conversation that already has messages", async () => {
    const { calls } = backend({
      "GET /api/conversations/c9/messages": () =>
        messagePage([{ seq: 1, role: "user", content: "Câu đã gửi", created_at: "2026-12-16T08:00:00Z" }]),
    });
    renderApp({ pathname: "/chat/c9", state: { firstMessage: PRIVATE_WORDS } });
    expect(await screen.findByText("Câu đã gửi")).toBeInTheDocument();
    await waitFor(() => expect(router.location.state).toBeNull());
    expect(sent(calls)).toHaveLength(0);
  });

  it("does not send while an input method is still composing the word", async () => {
    const { calls } = backend();
    renderApp("/");
    const box = await screen.findByRole("textbox", { name: ASK });
    await userEvent.type(box, PRIVATE_WORDS);
    fireEvent.keyDown(box, { key: "Enter", isComposing: true });
    await act(() => new Promise((done) => setTimeout(done, 20)));
    expect(calls.filter((call) => call.method === "POST")).toHaveLength(0);
    fireEvent.keyDown(box, { key: "Enter" });
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true));
  });

  it("asks for words instead of opening an empty conversation", async () => {
    const { calls } = backend();
    const user = userEvent.setup();
    renderApp("/");
    await user.click(await screen.findByRole("button", { name: "Gửi cho trợ lý" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Hãy mô tả vấn đề trước khi gửi.");
    expect(screen.getByRole("textbox", { name: ASK })).toHaveFocus();
    expect(opened(calls)).toHaveLength(0);
  });

  it("fills the box from a suggestion without sending, and keeps typed words", async () => {
    const { calls } = backend();
    const user = userEvent.setup();
    renderApp("/");
    const box = await screen.findByRole("textbox", { name: ASK });
    await user.click(screen.getByRole("button", { name: "Quên mật khẩu" }));
    expect(box).toHaveValue("Tôi quên mật khẩu, cần đặt lại.");
    await user.click(screen.getByRole("button", { name: "Tài khoản bị khóa" }));
    expect(box).toHaveValue("Tài khoản của tôi bị khóa.");
    expect(box).toHaveFocus();

    await user.clear(box);
    await user.type(box, "Từ sáng nay");
    await user.click(screen.getByRole("button", { name: "VPN không kết nối" }));
    expect(box).toHaveValue("Từ sáng nay\nVPN trên máy tôi không kết nối được.");
    expect(opened(calls)).toHaveLength(0);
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
    expect(await within(await screen.findByRole("main")).findByRole("link", { name: "Đăng nhập" })).toHaveAttribute("href", "/login");
    expect(screen.getByRole("textbox", { name: ASK })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Xin quyền thư mục" })).toBeNull();
    expect(summary()).toBeNull();
    expect(paths(calls)).toEqual(["/api/auth/me"]);
    expect(document.title).toBe("Trang chủ · Agent 67");
  });

  it("counts only unfinished tickets for an employee, and does not ask for the queue", async () => {
    const { calls } = backend({
      "GET /api/tickets": () =>
        ticketPage([
          myTicket({ number: "INC-000201", status: "in_progress" }),
          myTicket({ number: "INC-000202", status: "closed" }),
          myTicket({ number: "INC-000203", status: "resolved" }),
        ]),
    });
    renderApp("/");
    await screen.findByRole("list", { name: "Việc đang chờ" });
    expect(links()).toEqual([["1 ticket đang mở", "/tickets"]]);
    expect(paths(calls)).toEqual(["/api/auth/me", "/api/tickets"]);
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

  it("says nothing when nothing waits", async () => {
    const { calls } = backend();
    renderApp("/");
    await screen.findByRole("textbox", { name: ASK });
    await waitFor(() => expect(paths(calls)).toContain("/api/tickets"));
    expect(summary()).toBeNull();
  });

  it("shows why a count is missing", async () => {
    backend({ "GET /api/tickets": () => apiError(500, "internal", "lỗi máy chủ") });
    renderApp("/");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("sends an account that must change its password there first", async () => {
    backend({ "GET /api/auth/me": () => ({ ...employee, must_change_password: true }) });
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Đổi mật khẩu" })).toBeInTheDocument();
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

  it("opens the home page when no page was asked for", async () => {
    signInBackend();
    renderApp("/login");
    await signIn();
    expect(await screen.findByRole("heading", { level: 1, name: HEADING })).toBeInTheDocument();
    expect(router.location.pathname).toBe("/");
  });

  it("goes back to the page that asked for the sign-in", async () => {
    signInBackend();
    renderApp("/tickets");
    await signIn();
    await waitFor(() => expect(router.location.pathname).toBe("/tickets"));
    expect(await screen.findByRole("heading", { level: 1, name: "Ticket" })).toBeInTheDocument();
  });
});
