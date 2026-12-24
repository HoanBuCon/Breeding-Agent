import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { conversation, messagePage } from "./fixtures";
import { apiError, controlledStream, employee, type Handler, mockBackend, NEVER_ENDING, renderApp } from "./harness";

afterEach(() => vi.restoreAllMocks());
beforeEach(() => window.localStorage.clear());

const chatHandlers = (me: Handler, items: readonly unknown[] = []): Record<string, Handler> => ({
  "GET /api/auth/me": me,
  "GET /api/conversations": () => [],
  "GET /api/conversations/c1": () => conversation(),
  "GET /api/conversations/c1/messages": () => messagePage(items),
  "GET /api/conversations/c1/events": NEVER_ENDING,
});

describe("the notice under the composer", () => {
  it("is there before anything is typed and describes the message box", async () => {
    mockBackend(chatHandlers(() => employee));
    renderApp("/chat/c1");
    const box = await screen.findByRole("textbox", { name: "Tin nhắn" });
    expect(box).toHaveAccessibleDescription(/IT và người duyệt đọc.*Đừng gửi mật khẩu/);
  });
});

function chatBackend(extra: Record<string, Handler> = {}) {
  return mockBackend({
    "GET /api/auth/me": () => employee,
    "GET /api/conversations": () => [],
    "GET /api/conversations/c1": () => conversation(),
    "GET /api/conversations/c1/messages": () => messagePage([]),
    "GET /api/conversations/c1/events": NEVER_ENDING,
    ...extra,
  });
}

describe("the sign-in hint in a visitor's chat", () => {
  it.each([
    ["a visitor", () => apiError(401, "unauthorized", "Chưa đăng nhập"), 1],
    ["a signed-in employee", () => employee, 0],
  ])("for %s", async (_who, me, shown) => {
    mockBackend(chatHandlers(me));
    renderApp("/chat/c1");
    await screen.findByRole("textbox", { name: "Tin nhắn" });
    expect(screen.queryAllByText(/trợ lý tra được thêm tài liệu nội bộ/)).toHaveLength(shown);
  });
});

describe("chat", () => {
  it("shows the OTP box when the turn asks for it, and sends the code to /otp only", async () => {
    const user = userEvent.setup();
    const backend = chatBackend({
      "POST /api/conversations/c1/messages": () => ({ reply: null, ui_action: "otp_input" }),
      "POST /api/conversations/c1/otp": () => ({ reply: "Đã xác minh", ui_action: null }),
    });
    renderApp("/chat/c1");
    await user.type(await screen.findByLabelText("Tin nhắn"), "tôi bị khóa tài khoản{Enter}");
    const box = await screen.findByRole("form", { name: "Nhập mã OTP" });
    await user.type(within(box).getByLabelText(/Nhập mã xác minh/), "482913{Enter}");

    await waitFor(() => expect(screen.queryByRole("form", { name: "Nhập mã OTP" })).toBeNull());
    const otpCalls = backend.calls.filter((call) => call.path.endsWith("/otp"));
    expect(otpCalls).toHaveLength(1);
    expect(otpCalls[0]?.body).toEqual({ code: "482913" });
    const messageCalls = backend.calls.filter((call) => call.path.endsWith("/messages") && call.method === "POST");
    expect(JSON.stringify(messageCalls)).not.toContain("482913");
  });

  it("says how many tries are left after a wrong code and keeps the box ready", async () => {
    const user = userEvent.setup();
    chatBackend({
      "GET /api/conversations/c1": () => conversation({ awaiting_otp: true }),
      "POST /api/conversations/c1/otp": () => ({ reply: "Mã chưa đúng. Bạn còn 2 lần thử.", ui_action: "otp_input" }),
    });
    renderApp("/chat/c1");
    const input = await screen.findByLabelText(/Nhập mã xác minh/);
    await user.type(input, "000000");
    await user.click(screen.getByRole("button", { name: "Xác minh" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Mã chưa đúng. Bạn còn 2 lần thử.");
    expect(input).toHaveAccessibleDescription("Mã chưa đúng. Bạn còn 2 lần thử.");
    expect(input).toHaveFocus();
    expect(input).toHaveValue("");
  });

  it("shows the OTP box when the conversation was reloaded while waiting for a code", async () => {
    chatBackend({ "GET /api/conversations/c1": () => conversation({ awaiting_otp: true }) });
    renderApp("/chat/c1");
    expect(await screen.findByRole("form", { name: "Nhập mã OTP" })).toBeInTheDocument();
  });

  it("shows the rejection reason on the card as plain text that keeps its line breaks", async () => {
    const stream = controlledStream();
    chatBackend({ "GET /api/conversations/c1/events": () => stream.response() });
    renderApp("/chat/c1");
    await screen.findByLabelText("Tin nhắn");
    const reason = "<b>Không</b> đúng phòng ban\nLiên hệ quản lý " + "x".repeat(200);
    stream.send(
      `event: approval_decided\nid: 5\ndata: ${JSON.stringify({ type: "approval_decided", approval_number: "APR-000046", outcome: "rejected", ticket_number: "INC-000124", rejection_reason: reason })}\n\n`,
    );
    const label = await screen.findByText("Lý do từ chối:");
    const text = label.closest("p");
    expect(text?.textContent).toContain(reason);
    expect(text).toHaveClass("whitespace-pre-wrap", "break-words");
    expect(text?.querySelector("b")).toBeNull();
  });
});

describe("chat: where the event stream starts", () => {
  const afterIds = () => {
    const seen: (string | null)[] = [];
    const handler: Handler = ({ url }) => {
      seen.push(url.searchParams.get("after_id"));
      return new Response(new ReadableStream(), { status: 200 });
    };
    return { seen, handler };
  };

  it("starts just before the oldest event the agent has not reported", async () => {
    const { seen, handler } = afterIds();
    chatBackend({
      "GET /api/conversations/c1": () => conversation({ last_event_id: 9, first_unreported_event_id: 5 }),
      "GET /api/conversations/c1/events": handler,
    });
    renderApp("/chat/c1");
    await waitFor(() => expect(seen).toEqual(["4"]));
  });
});
