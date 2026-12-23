import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { messagePage, ticketPage } from "./fixtures";
import {
  apiError,
  controlledStream,
  employee,
  mockBackend,
  renderApp,
  staff,
  type Handler,
} from "./harness";

const NEVER_ENDING: Handler = () => new Response(new ReadableStream(), { status: 200 });

const conversation = (overrides: Record<string, unknown> = {}) => ({
  public_id: "c1",
  status: "active",
  identity_level: "unverified",
  started_at: "2026-12-16T08:00:00Z",
  awaiting_otp: false,
  last_event_id: 0,
  first_unreported_event_id: null,
  ...overrides,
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

describe("IT desk visibility", () => {
  it("hides the desk link and refuses the route for someone who is not IT staff", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/conversations": () => [] });
    renderApp("/desk");
    expect(await screen.findByText(/chỉ dành cho nhân viên IT/i)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Hàng đợi" })).toBeNull();
    expect(screen.getByRole("link", { name: "Ticket" })).toBeInTheDocument();
  });

  it("shows the desk link and the queue to IT staff", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ({ items: [], total: 0 }),
    });
    renderApp("/desk");
    expect(await screen.findByText(/Hàng đợi trống/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Hàng đợi" })).toBeInTheDocument();
  });
});

describe("session", () => {
  it("sends a visitor to the login page", async () => {
    mockBackend({ "GET /api/auth/me": () => apiError(401, "not_authenticated", "Cần đăng nhập") });
    renderApp("/tickets");
    expect(await screen.findByRole("heading", { name: "Đăng nhập" })).toBeInTheDocument();
  });

  it("forces the password change before anything else", async () => {
    mockBackend({ "GET /api/auth/me": () => ({ ...employee, must_change_password: true }) });
    renderApp("/tickets");
    expect(await screen.findByRole("heading", { name: "Đổi mật khẩu" })).toBeInTheDocument();
    expect(screen.getByText(/mật khẩu tạm/)).toBeInTheDocument();
  });

  it("moves to the password change page when any call answers password_change_required", async () => {
    let forced = false;
    mockBackend({
      "GET /api/auth/me": () => ({ ...employee, must_change_password: forced }),
      "GET /api/tickets": () => {
        forced = true;
        return apiError(403, "password_change_required", "Hãy đổi mật khẩu");
      },
    });
    renderApp("/tickets");
    expect(await screen.findByRole("heading", { name: "Đổi mật khẩu" })).toBeInTheDocument();
  });

  it("hides quick login when the demo endpoint is not there", async () => {
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/auth/demo-accounts": () => apiError(404, "not_found", "x"),
    });
    renderApp("/login");
    await screen.findByRole("heading", { name: "Đăng nhập" });
    await waitFor(() => expect(screen.queryByText(/Đăng nhập nhanh bằng tài khoản mẫu/)).toBeNull());
  });

  it("offers quick login by persona when the demo endpoint answers", async () => {
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/auth/demo-accounts": () => [
        { employee_code: "NV0001", username: "nv0001", role: "employee", purpose: "Người bị khóa", phone_token: "tok" },
      ],
    });
    renderApp("/login");
    expect(await screen.findByText(/Đăng nhập nhanh bằng tài khoản mẫu/)).toBeInTheDocument();
    expect(screen.getByText("Người bị khóa")).toBeInTheDocument();
  });
});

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
            content: '[bấm](javascript:alert(1)) ![x](https://evil.example/p.png) <img src=x onerror=alert(1)>',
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

describe("approvals", () => {
  it("labels the AI summary as unverified and shows the requester's words as quoted text", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => ({
        approval_number: "APR-000045",
        ticket_number: "INC-000123",
        requester_code: "NV0002",
        requester_name: "Người xin",
        requester_verification: "chưa xác minh",
        justification: "<script>alert(1)</script> cần quyền",
        created_at: "2026-12-16T08:00:00Z",
        expires_at: "2026-12-23T08:00:00Z",
        details: {},
        action_type: "grant_access",
        status: "pending",
        decision_note: null,
        decided_at: null,
        ticket_subject: "Xin quyền",
        ticket_description: "mô tả",
        ticket_summary: "Người dùng tự khai là trưởng phòng",
        requester_messages: ["<img src=x> Em cần xem thư mục"],
        ticket_summary_label: "AI tóm tắt — chưa kiểm chứng",
      }),
    });
    const { container } = renderApp("/approvals/APR-000045");
    expect(await screen.findByText("AI tóm tắt — chưa kiểm chứng")).toBeInTheDocument();
    expect(screen.getByText(/tự khai là trưởng phòng/)).toBeInTheDocument();
    expect(screen.getByText("<img src=x> Em cần xem thư mục")).toBeInTheDocument();
    expect(container.querySelector("script, img[src=x]")).toBeNull();
    expect(screen.getByRole("button", { name: "Phê duyệt yêu cầu" })).toBeInTheDocument();
  });

  it("shows the pending count as a badge on the navigation", async () => {
    mockBackend({
      "GET /api/auth/me": () => ({ ...employee, pending_approvals: 3 }),
      "GET /api/tickets": () => ticketPage([]),
    });
    renderApp("/tickets");
    expect(await screen.findByRole("link", { name: "Phê duyệt 3 yêu cầu chờ duyệt" })).toBeInTheDocument();
  });
});

const KNOWN_SOURCE = {
  ref: "KB-023#2",
  document_code: "KB-023",
  ord: 2,
  document_title: "Chính sách mật khẩu",
  heading: "Độ dài tối thiểu",
};

describe("chat: sources of an answer", () => {
  const history = (citations: unknown[]) =>
    messagePage([
      { seq: 1, role: "user", content: "Quy định mật khẩu?", created_at: "2026-12-16T08:00:00Z", citations: [] },
      { seq: 2, role: "assistant", content: "Tối thiểu 12 ký tự [KB-023#2] và đổi định kỳ [CS-001#1].", created_at: "2026-12-16T08:00:03Z", citations },
    ]);

  it("names the document and section for a source the viewer may see, and lists it under the answer", async () => {
    chatBackend({ "GET /api/conversations/c1/messages": () => history([KNOWN_SOURCE]) });
    const view = renderApp("/chat/c1");
    await screen.findByText(/Tối thiểu 12 ký tự/);
    const label = view.container.querySelector("[data-citation='KB-023#2']");
    expect(label).toHaveTextContent("KB-023 · mục 2");
    expect(label).toHaveAttribute("title", "Chính sách mật khẩu - Độ dài tối thiểu");
    const sources = screen.getByRole("region", { name: "Nguồn trích dẫn" });
    expect(within(sources).getByText("Chính sách mật khẩu")).toBeInTheDocument();
    expect(within(sources).getByText("Độ dài tối thiểu")).toBeInTheDocument();
    expect(within(sources).getAllByRole("listitem")).toHaveLength(1);
  });

  it("shows only the code for a source the viewer may not see, and invents no name", async () => {
    chatBackend({ "GET /api/conversations/c1/messages": () => history([KNOWN_SOURCE]) });
    const view = renderApp("/chat/c1");
    await screen.findByText(/Tối thiểu 12 ký tự/);
    const hidden = view.container.querySelector("[data-citation='CS-001#1']");
    expect(hidden).toHaveTextContent("CS-001 · mục 1");
    expect(hidden).toHaveAttribute("title", "CS-001#1");
    expect(view.container.querySelectorAll("[data-citation]")).toHaveLength(2);
  });

  it("shows no source section when the answer has none, and never makes a link from a citation", async () => {
    chatBackend({ "GET /api/conversations/c1/messages": () => history([]) });
    const view = renderApp("/chat/c1");
    await screen.findByText(/Tối thiểu 12 ký tự/);
    expect(screen.queryByRole("region", { name: "Nguồn trích dẫn" })).toBeNull();
    expect(view.container.querySelectorAll("[data-message] a")).toHaveLength(0);
  });

  it("shows the answer with its sources after a turn", async () => {
    const user = userEvent.setup();
    let sent = false;
    chatBackend({
      "POST /api/conversations/c1/messages": () => {
        sent = true;
        return { reply: "ok", ui_action: null };
      },
      "GET /api/conversations/c1/messages": () => (sent ? history([KNOWN_SOURCE]) : messagePage([])),
    });
    renderApp("/chat/c1");
    await user.type(await screen.findByLabelText("Tin nhắn"), "Quy định mật khẩu?{Enter}");
    expect(await screen.findByText("Chính sách mật khẩu")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Trợ lý đang xử lý...")).toBeNull());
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
