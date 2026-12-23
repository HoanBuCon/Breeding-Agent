import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { splitPurpose } from "@/features/auth/LoginPage";
import { approvalDetail, approvalPage, approvalSummary, conversationItem, deskSummary, deskTicket, messagePage, myTicket, ticketPage } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, staff, type Handler } from "./harness";

const NEVER_ENDING: Handler = () => new Response(new ReadableStream(), { status: 200 });

beforeEach(() => window.localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

function stubNarrowScreen() {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query.includes("max-width"),
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
}

describe("sidebar active mark", () => {
  it.each([
    ["expanded", false],
    ["collapsed", true],
  ])("marks the open section when the sidebar is %s", async (_name, collapsed) => {
    if (collapsed) window.localStorage.setItem("sidebar-collapsed", "true");
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket() });
    renderApp("/desk/INC-000123");
    const desk = await screen.findByRole("link", { name: "Hàng đợi" });
    const nav = screen.getByRole("navigation", { name: "Chính" });
    expect(desk).toHaveAttribute("aria-current", "page");
    expect(desk).toHaveClass("bg-selected");
    expect(within(nav).getByRole("link", { name: "Chat" })).not.toHaveAttribute("aria-current");
  });

  it("colors the pending-approval count in the brand colour, not as an error", async () => {
    mockBackend({ "GET /api/auth/me": () => ({ ...employee, pending_approvals: 2 }), "GET /api/tickets": () => ticketPage([]) });
    renderApp("/tickets");
    const link = await screen.findByRole("link", { name: "Phê duyệt 2 yêu cầu chờ duyệt" });
    const count = within(link).getByText("2");
    expect(count).toHaveClass("bg-brand");
    expect(count).not.toHaveClass("bg-destructive");
  });

  it("keeps the count in the link name when the sidebar is collapsed and on the bottom bar", async () => {
    window.localStorage.setItem("sidebar-collapsed", "true");
    mockBackend({ "GET /api/auth/me": () => ({ ...employee, pending_approvals: 2 }), "GET /api/tickets": () => ticketPage([]) });
    const collapsed = renderApp("/tickets");
    expect(await screen.findByRole("link", { name: "Phê duyệt, 2 yêu cầu chờ duyệt" })).toBeInTheDocument();
    collapsed.unmount();

    stubNarrowScreen();
    renderApp("/tickets");
    expect(await screen.findByRole("link", { name: "Phê duyệt 2 yêu cầu chờ duyệt" })).toBeInTheDocument();
  });
});

describe("narrow screens", () => {
  it("uses a bottom navigation bar and no collapse button", async () => {
    stubNarrowScreen();
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    renderApp("/tickets");
    await screen.findByRole("link", { name: "Phê duyệt" });
    const nav = screen.getByRole("navigation", { name: "Chính" });
    expect(nav.closest("aside")).toBeNull();
    expect(within(nav).getAllByRole("link")).toHaveLength(4);
    expect(screen.queryByRole("button", { name: /thanh điều hướng/ })).toBeNull();
  });

  it("subtracts the bottom bar from the height a list page may use, and only on narrow screens", async () => {
    stubNarrowScreen();
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    const narrow = renderApp("/tickets");
    await screen.findByRole("link", { name: "Phê duyệt" });
    expect(narrow.container.querySelector("[data-bottom-nav]")).not.toBeNull();
    narrow.unmount();
    vi.unstubAllGlobals();
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    const wide = renderApp("/tickets");
    await screen.findByRole("link", { name: "Phê duyệt" });
    expect(wide.container.querySelector("[data-bottom-nav]")).toBeNull();
  });

  it("shows my tickets as cards instead of a table", async () => {
    stubNarrowScreen();
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([deskSummary()]) });
    renderApp("/tickets");
    expect(await screen.findByText("Không vào được VPN từ nhà")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByRole("link", { name: /INC-000123/ })).toBeInTheDocument();
  });

  it("lets the user open an older conversation from a list above the chat", async () => {
    stubNarrowScreen();
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/conversations": () => [conversationItem],
      "GET /api/conversations/c1": () => ({ public_id: "c1", status: "active", identity_level: "unverified", started_at: conversationItem.started_at, awaiting_otp: false, last_event_id: 0, first_unreported_event_id: null }),
      "GET /api/conversations/c1/messages": () => messagePage([]),
      "GET /api/conversations/c1/events": NEVER_ENDING,
    });
    const user = userEvent.setup();
    renderApp("/chat");
    expect(screen.queryByRole("navigation", { name: "Hội thoại của tôi" })).toBeNull();
    expect(await screen.findByText(/danh sách phía trên/)).toBeInTheDocument();
    await user.selectOptions(await screen.findByRole("combobox", { name: "Hội thoại" }), "c1");
    expect(await screen.findByLabelText("Tin nhắn")).toBeInTheDocument();
  });

  it("points to the list on the left only when there is a list on the left", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/conversations": () => [] });
    renderApp("/chat");
    expect(await screen.findByText(/ở bên trái/)).toBeInTheDocument();
  });
});

describe("login page frame", () => {
  it("shows no sidebar and no second sign-in button to a visitor", async () => {
    mockBackend({ "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"), "GET /api/auth/demo-accounts": () => apiError(404, "not_found", "x") });
    renderApp("/login");
    await screen.findByRole("heading", { name: "Đăng nhập" });
    expect(screen.queryByRole("navigation", { name: "Chính" })).toBeNull();
    expect(screen.getAllByRole("button", { name: "Đăng nhập" })).toHaveLength(1);
    expect(screen.queryByRole("link", { name: "Đăng nhập" })).toBeNull();
  });

  it("names each demo button starting with its visible text, then the account code", async () => {
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/auth/demo-accounts": () => [{ employee_code: "NV0001", username: "nv0001", role: "employee", purpose: "Người bị khóa", phone_token: null }],
    });
    renderApp("/login");
    expect(await screen.findByRole("button", { name: "Dùng tài khoản này NV0001" })).toBeInTheDocument();
  });

  it("splits a demo account description into a headline and a detail", () => {
    expect(splitPurpose("Giám đốc. Ví dụ: xin quyền kho mã.")).toEqual({ headline: "Giám đốc.", detail: "Ví dụ: xin quyền kho mã." });
    expect(splitPurpose("Người bị khóa")).toEqual({ headline: "Người bị khóa", detail: "" });
  });
});

describe("missing and forbidden pages", () => {
  it.each([
    [404, "not_found", "Không tìm thấy"],
    [403, "forbidden", "Không có quyền truy cập"],
  ])("answers %i with its own block, a way back, no retry and no page title", async (status, code, title) => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/NOPE-1": () => apiError(status, code, "x") });
    renderApp("/desk/NOPE-1");
    expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Về hàng đợi" })).toHaveAttribute("href", "/desk");
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
    expect(screen.queryByRole("heading", { level: 1 })).toBeNull();
  });

  it("keeps the retry for a server error", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-1": () => apiError(500, "internal", "x") });
    renderApp("/desk/INC-1");
    expect(await screen.findByRole("button", { name: "Thử lại" })).toBeInTheDocument();
  });
});

describe("conversation and phone that do not exist", () => {
  it("shows the not-found block with a way back for a conversation", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/conversations": () => [],
      "GET /api/conversations/zzz": () => apiError(404, "not_found", "x"),
    });
    renderApp("/chat/zzz");
    expect(await screen.findByRole("heading", { name: "Không tìm thấy" })).toBeInTheDocument();
    expect(screen.getByText(/không phải chủ của nó/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Về trang chat" })).toHaveAttribute("href", "/chat");
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
  });

  it("shows the not-found block with its own hint for the simulated phone", async () => {
    mockBackend({ "GET /api/phone/tok": () => apiError(404, "not_found", "x") });
    renderApp("/phone/tok");
    expect(await screen.findByRole("heading", { name: "Không tìm thấy" })).toBeInTheDocument();
    expect(screen.getByText(/chỉ có ở chế độ demo/)).toBeInTheDocument();
  });
});

describe("filters on an empty list", () => {
  it("hides the filters of the IT queue while nothing exists, and shows them for a filter that matches nothing", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets": () => ({ items: [], total: 0 }) });
    const first = renderApp("/desk");
    await screen.findByText("Hàng đợi trống.");
    expect(screen.queryByLabelText("Trạng thái")).toBeNull();
    first.unmount();

    renderApp("/desk?priority=P1");
    await screen.findByText("Không có ticket khớp bộ lọc.");
    expect(screen.getByLabelText("Ưu tiên")).toBeInTheDocument();
  });

  it("hides the status filter on my tickets while I have none", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    renderApp("/tickets");
    await screen.findByText("Bạn chưa có yêu cầu nào.");
    expect(screen.queryByLabelText("Trạng thái")).toBeNull();
  });

  it("keeps the filter when tickets exist", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([deskSummary()]) });
    renderApp("/tickets");
    await screen.findByText("Không vào được VPN từ nhà");
    expect(screen.getByLabelText("Trạng thái")).toBeInTheDocument();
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
      "GET /api/conversations/c2": () => ({ public_id: "c2", status: "active", identity_level: "unverified", started_at: conversationItem.started_at, awaiting_otp: false, last_event_id: 0, first_unreported_event_id: null }),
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

describe("ticket detail pages", () => {
  it("shows no raw system values and puts code, title and badges in one header", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () =>
        deskTicket({ requester_verification: "session", category: "other", subcategory: "other", assigned_group: "L2_NETWORK", channel: "portal" }),
    });
    renderApp("/desk/INC-000123");
    const title = await screen.findByRole("heading", { level: 1, name: "Không vào được VPN từ nhà" });
    const header = title.closest("header")!;
    expect(within(header).getByText("INC-000123")).toBeInTheDocument();
    expect(within(header).getByText("Đang xử lý")).toBeInTheDocument();
    const page = screen.getByRole("main");
    for (const raw of ["session", "other / other", "L2_NETWORK", "portal"]) {
      expect(page).not.toHaveTextContent(raw);
    }
    expect(page).toHaveTextContent("Đã đăng nhập");
    expect(page).toHaveTextContent("Khác / Khác");
    expect(page).toHaveTextContent("L2 mạng");
    expect(page).toHaveTextContent("Cổng thông tin");
  });

  it("hides the AI summary when it only repeats the description", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () => myTicket({ agent_summary: "Đã thử khởi động lại máy nhưng vẫn báo lỗi xác thực." }),
    });
    renderApp("/tickets/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByLabelText("Tóm tắt do AI")).toBeNull();
  });

  it("shows a different AI summary with its label", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () => myTicket({ agent_summary: "Người dùng nghi ngờ lỗi VPN", agent_summary_label: "AI tóm tắt, chưa kiểm chứng" }),
    });
    renderApp("/tickets/INC-000123");
    const summary = await screen.findByLabelText("Tóm tắt do AI");
    expect(summary).toHaveTextContent("AI tóm tắt, chưa kiểm chứng");
    expect(summary).toHaveClass("bg-muted");
  });

  it("shows every date as dd/MM/yyyy HH:mm", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets/INC-000123": () => myTicket() });
    renderApp("/tickets/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.getByRole("main")).toHaveTextContent("16/12/2026 15:00");
  });
});

describe("desk actions", () => {
  it("gives every field a visible label", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "new", next_statuses: ["cancelled"] }) });
    renderApp("/desk/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    for (const label of ["Ưu tiên", "Ghi chú phân loại (tùy chọn)", "Lý do hủy (tùy chọn)", "Nội dung ghi chú"]) {
      const field = screen.getByLabelText(label);
      const visible = document.querySelector(`label[for="${field.id}"]`);
      expect(visible, label).not.toBeNull();
      expect(field).not.toHaveAttribute("aria-label");
    }
    const headings = (level: number) => screen.getAllByRole("heading", { level }).map((h) => h.textContent);
    expect(headings(2)).toEqual(["Lời người yêu cầu trong hội thoại (nguyên văn)", "Mô tả", "Thao tác", "Lịch sử và ghi chú nội bộ"]);
    expect(headings(3)).toEqual(["Phân loại và xác nhận ưu tiên", "Hủy ticket", "Người xử lý", "Chuyển nhóm xử lý", "Đánh dấu trùng"]);
  });

  it("has one primary button on the whole page, the next step in the header, and none in the side panel", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "new" }) });
    renderApp("/desk/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    const primary = within(screen.getByRole("main")).getAllByRole("button").filter((b) => b.classList.contains("bg-primary"));
    expect(primary.map((b) => b.textContent)).toEqual(["Phân loại ticket"]);
    expect(primary[0]!.closest("header")).not.toBeNull();
  });

  it("makes the status form the primary step of a ticket already being worked on", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket() });
    renderApp("/desk/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    const primary = within(screen.getByRole("main")).getAllByRole("button").filter((b) => b.classList.contains("bg-primary"));
    expect(primary.map((b) => b.getAttribute("aria-label"))).toEqual(["Cập nhật trạng thái"]);
    expect(primary[0]!.closest("aside")).not.toBeNull();
  });

  it("puts the actions before the history, so a narrow screen does not bury them", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket() });
    renderApp("/desk/INC-000123");
    const panel = await screen.findByRole("complementary", { name: "Thao tác và thuộc tính" });
    const history = screen.getByRole("list", { name: "Dòng thời gian" });
    expect(panel.compareDocumentPosition(history) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("approval decision", () => {
  it("will not reject without a reason, and says why next to the field", async () => {
    const backend = mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => approvalDetail,
      "POST /api/approvals/APR-000045/decision": () => ({ approval_number: "APR-000045", approval_status: "rejected", ticket_number: "INC-000123", ticket_status: "rejected" }),
    });
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    await user.click(await screen.findByRole("button", { name: "Từ chối yêu cầu" }));
    const note = screen.getByLabelText(/Ghi chú quyết định/);
    expect(note).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent("Hãy nhập lý do từ chối.");
    expect(note).toHaveFocus();
    expect(backend.calls.some((call) => call.method === "POST")).toBe(false);

    await user.type(note, "  Không đủ thẩm quyền ");
    await user.click(screen.getByRole("button", { name: "Từ chối yêu cầu" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Từ chối yêu cầu" }));
    expect(await screen.findByText(/Đã ghi quyết định:/)).toHaveTextContent(
      "Đã ghi quyết định: Đã từ chối. Ticket INC-000123 ở trạng thái bị từ chối.",
    );
    expect(backend.calls.find((call) => call.method === "POST")?.body).toEqual({ approve: false, note: "Không đủ thẩm quyền" });
  });

  it("approves without a reason and puts reject on the left, approve on the right", async () => {
    const backend = mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => approvalDetail,
      "POST /api/approvals/APR-000045/decision": () => ({ approval_number: "APR-000045", approval_status: "executed", ticket_number: "INC-000123", ticket_status: "resolved" }),
    });
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    const reject = await screen.findByRole("button", { name: "Từ chối yêu cầu" });
    const approve = screen.getByRole("button", { name: "Phê duyệt yêu cầu" });
    expect(reject.compareDocumentPosition(approve) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(approve).toHaveClass("bg-primary");
    expect(reject).toHaveClass("text-destructive");
    expect(reject).not.toHaveClass("bg-destructive");
    await user.click(approve);
    await waitFor(() => expect(backend.calls.filter((call) => call.method === "POST")).toHaveLength(1));
    expect(backend.calls.find((call) => call.method === "POST")?.body).toEqual({ approve: true });
  });

  it("labels the requester's verification in plain words and shows no raw detail keys", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => ({ ...approvalDetail, requester_verification: "session", details: { resource_code: "KT-CHUNGTU", resource_name: "Thư mục Chứng từ", odd_key: "x" } }),
    });
    renderApp("/approvals/APR-000045");
    await screen.findByRole("heading", { level: 1 });
    const page = screen.getByRole("main");
    for (const raw of ["session", "resource_code", "resource_name", "odd_key"]) expect(page).not.toHaveTextContent(raw);
    expect(page).toHaveTextContent("Mã tài nguyên");
    expect(page).toHaveTextContent("Thông tin thêm");
  });

  it("shows the verification in the list as a neutral badge", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/approvals": () => approvalPage([approvalSummary], 1, 1) });
    renderApp("/approvals");
    const badge = await screen.findByText("Chưa xác minh");
    expect(badge).toHaveClass("bg-muted");
    expect(badge).not.toHaveClass("bg-warning-subtle");
  });
});
