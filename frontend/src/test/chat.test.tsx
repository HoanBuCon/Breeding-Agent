import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { conversation, conversationItem, messagePage } from "./fixtures";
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

  it("stays in the description next to the empty-message error", async () => {
    mockBackend(chatHandlers(() => employee));
    const user = userEvent.setup();
    renderApp("/chat/c1");
    const box = await screen.findByRole("textbox", { name: "Tin nhắn" });
    await user.click(screen.getByRole("button", { name: "Gửi tin nhắn" }));
    expect(box).toHaveAccessibleDescription(/Hãy nhập nội dung tin nhắn.*Đừng gửi mật khẩu/);
  });
});

describe("chat list and empty state", () => {
  it("hides conversations nobody wrote in, except the one that is open", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/conversations": () => [
        conversationItem,
        { ...conversationItem, public_id: "c2", preview: "" },
        { ...conversationItem, public_id: "c3", preview: "" },
      ],
      "GET /api/conversations/c2": () => ({
        public_id: "c2",
        status: "active",
        identity_level: "unverified",
        started_at: conversationItem.started_at,
        awaiting_otp: false,
        last_event_id: 0,
        first_unreported_event_id: null,
      }),
      "GET /api/conversations/c2/messages": () => messagePage([]),
      "GET /api/conversations/c2/events": NEVER_ENDING,
    });
    renderApp("/chat/c2");
    const list = await screen.findByRole("navigation", { name: "Hội thoại của tôi" });
    expect(await within(list).findByText("Quy định mật khẩu?")).toBeInTheDocument();
    expect(within(list).getAllByRole("link")).toHaveLength(2);
    expect(within(list).getByText("Hội thoại mới")).toHaveClass("text-muted-foreground");
  });

  it("has one primary button for starting a conversation, not two", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/conversations": () => [] });
    renderApp("/chat");
    const sidebarStart = await screen.findByRole("button", { name: /Hội thoại mới/ });
    expect(sidebarStart).not.toHaveClass("bg-primary");
    expect(screen.getByRole("button", { name: "Bắt đầu hội thoại" })).toHaveClass("bg-primary");
  });

  it("keeps a primary start button for a visitor", async () => {
    mockBackend({ "GET /api/auth/me": () => apiError(401, "not_authenticated", "x") });
    renderApp("/chat");
    expect(await screen.findByRole("button", { name: "Bắt đầu hội thoại" })).toHaveClass("bg-primary");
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

describe("chat", () => {
  it("shows no OTP box on an ordinary turn", async () => {
    const user = userEvent.setup();
    chatBackend({
      "POST /api/conversations/c1/messages": () => ({ reply: "Xin chào!", ui_action: null }),
    });
    renderApp("/chat/c1");
    await user.type(await screen.findByLabelText("Tin nhắn"), "chào{Enter}");
    await waitFor(() => expect(screen.queryByText("Trợ lý đang xử lý...")).toBeNull());
    expect(screen.queryByLabelText(/OTP/)).toBeNull();
  });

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

  it("shows the OTP box when the server's stream asks for it", async () => {
    const stream = controlledStream();
    chatBackend({ "GET /api/conversations/c1/events": () => stream.response() });
    renderApp("/chat/c1");
    await screen.findByLabelText("Tin nhắn");
    expect(screen.queryByRole("form", { name: "Nhập mã OTP" })).toBeNull();
    stream.send('event: ui_action\ndata: {"type":"ui_action","action":"otp_input","label":"x"}\n\n');
    expect(await screen.findByRole("form", { name: "Nhập mã OTP" })).toBeInTheDocument();
  });

  it("shows the OTP box when the conversation was reloaded while waiting for a code", async () => {
    chatBackend({ "GET /api/conversations/c1": () => conversation({ awaiting_otp: true }) });
    renderApp("/chat/c1");
    expect(await screen.findByRole("form", { name: "Nhập mã OTP" })).toBeInTheDocument();
  });

  it("keeps the message and says so when the conversation is busy (409)", async () => {
    const user = userEvent.setup();
    chatBackend({
      "POST /api/conversations/c1/messages": () => apiError(409, "conversation_busy", "busy"),
    });
    renderApp("/chat/c1");
    const input = await screen.findByLabelText("Tin nhắn");
    await user.type(input, "xin chào{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent(/vẫn đang xử lý tin nhắn trước/);
    expect(screen.getByLabelText("Tin nhắn")).toHaveValue("xin chào");
  });

  it("does not send while an input method is still composing the word", async () => {
    const send = vi.fn(() => ({ reply: "ok", ui_action: null }));
    chatBackend({ "POST /api/conversations/c1/messages": send });
    renderApp("/chat/c1");
    const input = await screen.findByLabelText("Tin nhắn");
    await userEvent.type(input, "xin chào");
    fireEvent.keyDown(input, { key: "Enter", isComposing: true });
    expect(send).not.toHaveBeenCalled();
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() => expect(send).toHaveBeenCalledOnce());
  });

  it("renders the reply as safe markdown, never as HTML", async () => {
    chatBackend({
      "POST /api/conversations/c1/messages": () => ({ reply: "ok", ui_action: null }),
      "GET /api/conversations/c1/messages": () =>
        messagePage([
          { seq: 1, role: "user", content: "<b>chào</b>", created_at: "2026-12-16T08:00:00Z" },
          {
            seq: 2,
            role: "assistant",
            content: "[bấm](javascript:alert(1)) ![x](https://evil.example/p.png) <img src=x onerror=alert(1)>",
            created_at: "2026-12-16T08:00:01Z",
          },
        ]),
    });
    const { container } = renderApp("/chat/c1");
    await screen.findByText("<b>chào</b>");
    expect(container.querySelector("b, img, a[href^='javascript']")).toBeNull();
  });

  it("turns an approval result from the stream into a card", async () => {
    const stream = controlledStream();
    chatBackend({ "GET /api/conversations/c1/events": () => stream.response() });
    renderApp("/chat/c1");
    await screen.findByLabelText("Tin nhắn");
    stream.send(
      'event: approval_decided\nid: 4\ndata: {"type":"approval_decided","approval_number":"APR-000045","outcome":"executed","ticket_number":"INC-000123","item_name":"Chuột"}\n\n',
    );
    expect(await screen.findByText(/Kết quả phê duyệt APR-000045/)).toBeInTheDocument();
    expect(screen.getByText("Đã duyệt")).toBeInTheDocument();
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

  it("shows no rejection line for an approval that went through", async () => {
    const stream = controlledStream();
    chatBackend({ "GET /api/conversations/c1/events": () => stream.response() });
    renderApp("/chat/c1");
    await screen.findByLabelText("Tin nhắn");
    stream.send(
      'event: approval_decided\nid: 6\ndata: {"type":"approval_decided","approval_number":"APR-000047","outcome":"executed","ticket_number":"INC-000125","rejection_reason":"không nên hiện"}\n\n',
    );
    await screen.findByText(/Kết quả phê duyệt APR-000047/);
    expect(screen.queryByText("Lý do từ chối:")).toBeNull();
    expect(screen.queryByText(/không nên hiện/)).toBeNull();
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

  it("starts after the newest event when nothing is waiting", async () => {
    const { seen, handler } = afterIds();
    chatBackend({
      "GET /api/conversations/c1": () => conversation({ last_event_id: 9, first_unreported_event_id: null }),
      "GET /api/conversations/c1/events": handler,
    });
    renderApp("/chat/c1");
    await waitFor(() => expect(seen).toEqual(["9"]));
  });

  it("does not open the stream before the conversation is known, and opens it once after", async () => {
    const { seen, handler } = afterIds();
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    chatBackend({
      "GET /api/conversations/c1": async () => {
        await gate;
        return conversation({ last_event_id: 3 });
      },
      "GET /api/conversations/c1/events": handler,
    });
    renderApp("/chat/c1");
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(seen).toEqual([]);
    release();
    await waitFor(() => expect(seen).toEqual(["3"]));
  });

  it("does not reopen the stream when the conversation is loaded again", async () => {
    const user = userEvent.setup();
    const { seen, handler } = afterIds();
    let lastEventId = 3;
    chatBackend({
      "GET /api/conversations/c1": () => conversation({ last_event_id: lastEventId }),
      "GET /api/conversations/c1/events": handler,
      "POST /api/conversations/c1/messages": () => {
        lastEventId = 8;
        return { reply: null, ui_action: "otp_input" };
      },
      "POST /api/conversations/c1/otp": () => ({ reply: "xong", ui_action: null }),
    });
    renderApp("/chat/c1");
    await waitFor(() => expect(seen).toEqual(["3"]));
    await user.type(screen.getByLabelText("Tin nhắn"), "chào{Enter}");
    const box = await screen.findByRole("form", { name: "Nhập mã OTP" });
    await user.type(within(box).getByLabelText(/Nhập mã xác minh/), "123456{Enter}");
    await waitFor(() => expect(screen.queryByRole("form", { name: "Nhập mã OTP" })).toBeNull());
    expect(seen).toEqual(["3"]);
  });
});

describe("chat: the side list", () => {
  it("refreshes the conversation list after a turn, an OTP and a handoff", async () => {
    const user = userEvent.setup();
    let listCalls = 0;
    chatBackend({
      "GET /api/conversations": () => {
        listCalls += 1;
        return [];
      },
      "POST /api/conversations/c1/messages": () => ({ reply: null, ui_action: "otp_input" }),
      "POST /api/conversations/c1/otp": () => ({ reply: "xong", ui_action: null }),
      "POST /api/conversations/c1/handoff": () => ({ reply: "Đã tạo ticket", ticket_number: "INC-000001" }),
    });
    renderApp("/chat/c1");
    await screen.findByLabelText("Tin nhắn");
    await waitFor(() => expect(listCalls).toBe(1));

    await user.type(screen.getByLabelText("Tin nhắn"), "chào{Enter}");
    await waitFor(() => expect(listCalls).toBe(2));

    const box = await screen.findByRole("form", { name: "Nhập mã OTP" });
    await user.type(within(box).getByLabelText(/Nhập mã xác minh/), "123456{Enter}");
    await waitFor(() => expect(listCalls).toBe(3));

    await user.click(screen.getByRole("button", { name: "Gặp kỹ thuật viên" }));
    await waitFor(() => expect(listCalls).toBe(4));
  });
});
