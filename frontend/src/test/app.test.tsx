import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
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
  ...overrides,
});

function chatBackend(extra: Record<string, Handler> = {}) {
  return mockBackend({
    "GET /api/auth/me": () => employee,
    "GET /api/conversations": () => [],
    "GET /api/conversations/c1": () => conversation(),
    "GET /api/conversations/c1/messages": () => [],
    "GET /api/conversations/c1/events": NEVER_ENDING,
    ...extra,
  });
}

describe("IT desk visibility", () => {
  it("hides the desk link and refuses the route for someone who is not IT staff", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/conversations": () => [] });
    renderApp("/desk");
    expect(await screen.findByText(/chỉ dành cho nhân viên IT/i)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Cổng IT" })).toBeNull();
    expect(screen.getByRole("link", { name: "Ticket của tôi" })).toBeInTheDocument();
  });

  it("shows the desk link and the queue to IT staff", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ({ items: [], total: 0 }),
    });
    renderApp("/desk");
    expect(await screen.findByText(/Hàng đợi trống/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Cổng IT" })).toBeInTheDocument();
  });
});

describe("session", () => {
  it("sends a visitor to the login page", async () => {
    mockBackend({ "GET /api/auth/me": () => apiError(401, "not_authenticated", "Cần đăng nhập") });
    renderApp("/tickets");
    expect(await screen.findByRole("heading", { name: /Đăng nhập cổng IT Helpdesk/ })).toBeInTheDocument();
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
    await screen.findByRole("heading", { name: /Đăng nhập cổng/ });
    await waitFor(() => expect(screen.queryByText(/Chế độ demo/)).toBeNull());
  });

  it("offers quick login by persona when the demo endpoint answers", async () => {
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/auth/demo-accounts": () => [
        { employee_code: "NV0001", username: "nv0001", role: "employee", purpose: "Người bị khóa", phone_token: "tok" },
      ],
    });
    renderApp("/login");
    expect(await screen.findByText(/Chế độ demo/)).toBeInTheDocument();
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
    expect(await screen.findByRole("alert")).toHaveTextContent(/thử lại sau ít giây/);
    expect(screen.getByLabelText("Tin nhắn")).toHaveValue("xin chào");
  });

  it("renders the reply as safe markdown, never as HTML", async () => {
    chatBackend({
      "POST /api/conversations/c1/messages": () => ({ reply: "ok", ui_action: null }),
      "GET /api/conversations/c1/messages": () => [
        { seq: 1, role: "user", content: "<b>chào</b>", created_at: "2026-12-16T08:00:00Z" },
        {
          seq: 2,
          role: "assistant",
          content: '[bấm](javascript:alert(1)) ![x](https://evil.example/p.png) <img src=x onerror=alert(1)>',
          created_at: "2026-12-16T08:00:01Z",
        },
      ],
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
        ticket_summary_label: "AI tóm tắt — chưa kiểm chứng",
      }),
    });
    const { container } = renderApp("/approvals/APR-000045");
    expect(await screen.findByText("AI tóm tắt — chưa kiểm chứng")).toBeInTheDocument();
    expect(screen.getByText(/tự khai là trưởng phòng/)).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
    expect(screen.getByRole("button", { name: "Duyệt" })).toBeInTheDocument();
  });

  it("shows the pending count as a badge on the navigation", async () => {
    mockBackend({
      "GET /api/auth/me": () => ({ ...employee, pending_approvals: 3 }),
      "GET /api/tickets": () => [],
    });
    renderApp("/tickets");
    expect(await screen.findByLabelText("3 yêu cầu chờ duyệt")).toBeInTheDocument();
  });
});

describe("chat: empty frames and the side list", () => {
  const history = [
    { seq: 1, role: "user", content: "Quy định mật khẩu?", created_at: "2026-12-16T08:00:00Z" },
    { seq: 2, role: "assistant", content: "", created_at: "2026-12-16T08:00:01Z" },
    { seq: 3, role: "assistant", content: "  \n", created_at: "2026-12-16T08:00:02Z" },
    { seq: 4, role: "assistant", content: "Tối thiểu 12 ký tự [KB-023#2]", created_at: "2026-12-16T08:00:03Z" },
  ];

  it("draws no bubble for an assistant turn without text, and labels the citation", async () => {
    chatBackend({ "GET /api/conversations/c1/messages": () => history });
    const view = renderApp("/chat/c1");
    await screen.findByText("Quy định mật khẩu?");
    await screen.findByText(/Tối thiểu 12 ký tự/);
    // one bubble per visible message: user + the one real answer
    expect(view.container.querySelectorAll("div.max-w-\\[85\\%\\]")).toHaveLength(2);
    expect(view.container.querySelector("[data-citation='KB-023#2']")).not.toBeNull();
  });

  it("leaves no empty frame after the reply arrives", async () => {
    const user = userEvent.setup();
    let sent = false;
    chatBackend({
      "POST /api/conversations/c1/messages": () => {
        sent = true;
        return { reply: "ok", ui_action: null };
      },
      "GET /api/conversations/c1/messages": () => (sent ? history : []),
    });
    const view = renderApp("/chat/c1");
    await user.type(await screen.findByLabelText("Tin nhắn"), "Quy định mật khẩu?{Enter}");
    await screen.findByText(/Tối thiểu 12 ký tự/);
    await waitFor(() => expect(screen.queryByText("Trợ lý đang xử lý...")).toBeNull());
    const bubbles = [...view.container.querySelectorAll("div.max-w-\\[85\\%\\]")];
    expect(bubbles).toHaveLength(2);
    expect(bubbles.every((b) => (b.textContent ?? "").trim() !== "")).toBe(true);
  });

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
