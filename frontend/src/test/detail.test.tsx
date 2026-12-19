import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { approvalDetail, approvalPage, approvalSummary, deskSummary, deskTicket, myTicket, ticketPage } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, staff } from "./harness";

beforeEach(() => window.localStorage.clear());

const crumbLink = (name: string) => within(screen.getByRole("navigation", { name: "Đường dẫn" })).getByRole("link", { name });

describe("the way back to the list", () => {
  it("keeps the filters, the page and the order of the IT queue", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ticketPage([deskSummary()], 60),
      "GET /api/desk/tickets/INC-000123": () => deskTicket(),
    });
    const user = userEvent.setup();
    renderApp("/desk?status=in_progress&page=2&sort=priority&order=desc&size=50");
    await user.click(await screen.findByRole("link", { name: "INC-000123" }));
    await screen.findByRole("heading", { level: 1, name: "Không vào được VPN từ nhà" });
    const address = "/desk?status=in_progress&page=2&sort=priority&order=desc&size=50";
    expect(crumbLink("Hàng đợi")).toHaveAttribute("href", address);
    expect(screen.getByRole("link", { name: "Về hàng đợi" })).toHaveAttribute("href", address);
    await user.click(screen.getByRole("link", { name: "Về hàng đợi" }));
    expect(await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Bộ lọc đang áp dụng" })).toHaveTextContent("Trạng thái: Đang xử lý");
    expect(within(screen.getByRole("columnheader", { name: "Ưu tiên" })).getByRole("button")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Ưu tiên" })).toHaveAttribute("aria-sort", "descending");
  });

  it("goes to the plain queue when the page was opened from a link", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket() });
    renderApp("/desk/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(crumbLink("Hàng đợi")).toHaveAttribute("href", "/desk");
    expect(screen.getByRole("link", { name: "Về hàng đợi" })).toHaveAttribute("href", "/desk");
  });

  it("keeps the filter of my tickets", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets": () => ticketPage([deskSummary()], 1),
      "GET /api/tickets/INC-000123": () => myTicket(),
    });
    const user = userEvent.setup();
    renderApp("/tickets?status=resolved&sort=subject");
    await user.click(await screen.findByRole("link", { name: "INC-000123" }));
    await screen.findByRole("heading", { level: 1 });
    expect(crumbLink("Ticket của tôi")).toHaveAttribute("href", "/tickets?status=resolved&sort=subject");
    expect(screen.getByRole("link", { name: "Về danh sách ticket" })).toHaveAttribute("href", "/tickets?status=resolved&sort=subject");
  });

  it("keeps the filter when the list shows cards on a narrow screen", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: query.includes("max-width"),
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }));
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets": () => ticketPage([deskSummary()], 1),
      "GET /api/tickets/INC-000123": () => myTicket(),
    });
    const user = userEvent.setup();
    renderApp("/tickets?status=resolved&page=1");
    await user.click(await screen.findByRole("link", { name: /INC-000123/ }));
    await screen.findByRole("heading", { level: 1 });
    expect(screen.getByRole("link", { name: "Về danh sách ticket" })).toHaveAttribute("href", "/tickets?status=resolved&page=1");
  });

  it("keeps the tab of the approvals in the breadcrumb", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals": () => approvalPage([approvalSummary], 1),
      "GET /api/approvals/APR-000045": () => approvalDetail,
    });
    const user = userEvent.setup();
    renderApp("/approvals?tab=done&page=2");
    await user.click(await screen.findByRole("link", { name: "APR-000045" }));
    await screen.findByRole("heading", { level: 1 });
    expect(crumbLink("Phê duyệt")).toHaveAttribute("href", "/approvals?tab=done&page=2");
  });
});

describe("the summary header of a ticket", () => {
  it("holds code, subject, status, priority, SLA, requester, assignee and the next step of IT", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-16T20:00:00Z"));
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "triaged", sla_resolve_due: "2026-12-17T08:00:00Z", created_at: "2026-12-16T08:00:00Z" }),
    });
    renderApp("/desk/INC-000123");
    const header = (await screen.findByRole("heading", { level: 1 })).closest("header")!;
    expect(header).toHaveClass("md:sticky");
    expect(within(header).getByText("INC-000123")).toBeInTheDocument();
    expect(within(header).getByText("Đã phân loại")).toBeInTheDocument();
    expect(within(header).getByText("P2")).toBeInTheDocument();
    expect(header).toHaveTextContent("Hạn SLA: còn 12 giờ");
    expect(header).toHaveTextContent("Người yêu cầu: Nhân viên thường (NV0001)");
    expect(header).toHaveTextContent("Người xử lý: Nhân viên IT");
    expect(within(header).getAllByRole("button").filter((b) => b.classList.contains("bg-primary")).map((b) => b.textContent)).toEqual(["Bắt đầu xử lý"]);
  });

  it("starts the work with one click of the primary action", async () => {
    const backend = mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "triaged" }),
      "POST /api/desk/tickets/INC-000123/status": () => ({ ticket_number: "INC-000123", status: "in_progress" }),
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Bắt đầu xử lý" }));
    await waitFor(() => expect(backend.calls.find((c) => c.method === "POST")?.body).toEqual({ status: "in_progress" }));
  });

  it("offers to claim a ticket nobody holds, and the triage first for a new one", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "in_progress", assignee_code: null, assignee_name: null }),
    });
    renderApp("/desk/INC-000123");
    const header = (await screen.findByRole("heading", { level: 1 })).closest("header")!;
    expect(within(header).getByRole("button", { name: "Nhận ticket" })).toBeInTheDocument();
    expect(header).toHaveTextContent("Người xử lý: Chưa nhận");
  });

  it("has no primary action for a ticket that waits for an approval", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "pending_approval" }) });
    renderApp("/desk/INC-000123");
    const header = (await screen.findByRole("heading", { level: 1 })).closest("header")!;
    expect(within(header).queryAllByRole("button")).toHaveLength(0);
  });

  it("moves focus to the form the primary action points at", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "new" }) });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = scrolled;
    await user.click(await screen.findByRole("button", { name: "Phân loại ticket" }));
    const heading = screen.getByRole("heading", { name: "Phân loại và xác nhận ưu tiên" });
    expect(heading).toHaveFocus();
    expect(scrolled.mock.contexts).toEqual([heading]);
    expect(scrolled).toHaveBeenCalledWith({ block: "start" });
  });

  it("shows my ticket with its SLA and group, and never an assignee", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets/INC-000123": () => myTicket() });
    renderApp("/tickets/INC-000123");
    const header = (await screen.findByRole("heading", { level: 1 })).closest("header")!;
    expect(header).toHaveTextContent("Hạn SLA:");
    expect(header).toHaveTextContent("Nhóm xử lý: L1");
    expect(header).not.toHaveTextContent("Người xử lý");
  });
});

describe("the timeline of a ticket", () => {
  const events = [
    { event_type: "created", actor_type: "agent", payload: { status: "new", priority: "P2" }, created_at: "2026-12-16T08:00:00Z" },
    { event_type: "assigned", actor_type: "staff", payload: { assignee_id: 7 }, created_at: "2026-12-16T09:00:00Z" },
    { event_type: "status_changed", actor_type: "staff", payload: { from: "new", to: "triaged", note: "Đã gọi lại" }, created_at: "2026-12-16T10:00:00Z" },
    { event_type: "comment", actor_type: "staff", payload: { text: "Xác minh bằng điện thoại" }, created_at: "2026-12-16T11:00:00Z" },
    { event_type: "auto_closed", actor_type: "system", payload: { after_working_days: 3, deadline: "2026-12-20" }, created_at: "2026-12-17T08:00:00Z" },
    { event_type: "reopened", actor_type: "employee", payload: { reason: "Vẫn lỗi" }, created_at: "2026-12-17T09:00:00Z" },
  ];

  it("lists the events in order, each with time, actor and a Vietnamese sentence, and no raw value", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket({ events }) });
    renderApp("/desk/INC-000123");
    const list = await screen.findByRole("list", { name: "Dòng thời gian" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(6);
    expect(items[0]).toHaveTextContent("16/12/2026 15:00Trợ lý AITạo ticket, trạng thái Mới, ưu tiên P2 (cao).");
    expect(items[1]).toHaveTextContent("IT" + "Nhận xử lý ticket.");
    expect(items[2]).toHaveTextContent("Đổi trạng thái từ Mới sang Đã phân loại.");
    expect(items[2]).toHaveTextContent("Ghi chú nội bộ: Đã gọi lại");
    expect(items[3]).toHaveTextContent("Thêm ghi chú nội bộ.");
    expect(items[3]).toHaveTextContent("Xác minh bằng điện thoại");
    expect(within(items[3]!).getByText("Nội bộ")).toBeInTheDocument();
    expect(items[4]).toHaveTextContent("Hệ thống" + "Tự động đóng ticket sau 3 ngày làm việc không có phản hồi.");
    expect(items[5]).toHaveTextContent("Người yêu cầu" + "Mở lại ticket.");
    for (const raw of ["assignee_id", "status_changed", "after_working_days", "deadline", "triaged"]) expect(list).not.toHaveTextContent(raw);
    expect(within(items[0]!).getByText("16/12/2026 15:00").tagName).toBe("TIME");
  });

  it("shows the requester the public events, without a badge for internal notes", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () => myTicket({ events: [events[0], events[5]] }),
    });
    renderApp("/tickets/INC-000123");
    const list = await screen.findByRole("list", { name: "Dòng thời gian" });
    expect(within(list).queryByText("Nội bộ")).toBeNull();
    expect(list).toHaveTextContent("Lý do: Vẫn lỗi");
  });
});

describe("a rejected request on the requester's ticket", () => {
  it("shows the reason whole, and breaks a word longer than the line", async () => {
    const reason = `Xem quy định tại https://intranet.example/${"a".repeat(200)}`;
    const decided = { event_type: "approval_decided" as const, actor_type: "employee" as const, created_at: "2026-12-16T08:00:00Z", payload: { approval_number: "APR-000046", outcome: "rejected", rejection_reason: reason } };
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets/INC-000123": () => myTicket({ status: "rejected", events: [decided] }) });
    renderApp("/tickets/INC-000123");
    const note = (await screen.findByText("Lý do từ chối:")).closest("p");
    expect(note).toHaveTextContent(reason);
    expect(note).toHaveClass("break-words", "whitespace-pre-wrap");
  });
});

describe("reopening my ticket", () => {
  const resolved = (until: string | null) => myTicket({ status: "resolved", reopen_until: until });
  const backendWith = (ticket: () => unknown) =>
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": ticket,
      "POST /api/tickets/INC-000123/reopen": () => ({ ticket_number: "INC-000123", status: "triaged" }),
    });

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-18T08:00:00Z"));
  });

  it("offers the button only while the window is open", async () => {
    backendWith(() => resolved("2026-12-20T08:00:00Z"));
    renderApp("/tickets/INC-000123");
    expect(await screen.findByRole("button", { name: "Mở lại ticket" })).toBeInTheDocument();
  });

  it.each([
    ["no window", null],
    ["a window that has closed", "2026-12-18T07:59:00Z"],
    ["a window that closes now", "2026-12-18T08:00:00Z"],
  ])("does not offer it with %s", async (_name, until) => {
    backendWith(() => resolved(until));
    renderApp("/tickets/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("button", { name: "Mở lại ticket" })).toBeNull();
  });

  it("will not send without a reason, says why under the field, and moves focus there", async () => {
    const backend = backendWith(() => resolved("2026-12-20T08:00:00Z"));
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Mở lại ticket" }));
    const field = screen.getByLabelText("Lý do mở lại");
    await user.click(screen.getByRole("button", { name: "Gửi yêu cầu mở lại" }));
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription("Hãy nhập lý do mở lại ticket.");
    expect(field).toHaveFocus();
    expect(backend.calls.some((call) => call.method === "POST")).toBe(false);
    await user.type(field, "  ");
    await user.click(screen.getByRole("button", { name: "Gửi yêu cầu mở lại" }));
    expect(backend.calls.some((call) => call.method === "POST")).toBe(false);
    await user.type(field, "Vẫn lỗi");
    expect(field).not.toHaveAttribute("aria-invalid");
  });

  it("sends the trimmed reason, refreshes the ticket and says it is reopened", async () => {
    let status = "resolved";
    const backend = mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () => myTicket({ status, reopen_until: status === "resolved" ? "2026-12-20T08:00:00Z" : null }),
      "POST /api/tickets/INC-000123/reopen": () => {
        status = "triaged";
        return { ticket_number: "INC-000123", status };
      },
    });
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Mở lại ticket" }));
    await user.type(screen.getByLabelText("Lý do mở lại"), "  Vẫn lỗi sau khi cài lại  ");
    await user.click(screen.getByRole("button", { name: "Gửi yêu cầu mở lại" }));
    await screen.findByText(/Đã mở lại ticket/);
    expect(backend.calls.find((call) => call.method === "POST")?.body).toEqual({ reason: "Vẫn lỗi sau khi cài lại" });
    await waitFor(() => expect(screen.queryByLabelText("Lý do mở lại")).toBeNull());
    expect(screen.queryByRole("button", { name: "Mở lại ticket" })).toBeNull();
    expect(screen.getByRole("heading", { level: 1 }).closest("header")).toHaveTextContent("Đã phân loại");
  });

  it("shows the server's refusal in the form and keeps the text", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () => resolved("2026-12-20T08:00:00Z"),
      "POST /api/tickets/INC-000123/reopen": () => apiError(409, "ticket_not_reopenable", "Ticket đã quá hạn mở lại."),
    });
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Mở lại ticket" }));
    await user.type(screen.getByLabelText("Lý do mở lại"), "Vẫn lỗi");
    await user.click(screen.getByRole("button", { name: "Gửi yêu cầu mở lại" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ticket đã quá hạn mở lại.");
    expect(screen.getByLabelText("Lý do mở lại")).toHaveValue("Vẫn lỗi");
    expect(screen.getByRole("button", { name: "Gửi yêu cầu mở lại" })).toBeEnabled();
  });

  it("limits the reason to what the server accepts, closes without sending on Hủy, and has one primary button", async () => {
    const backend = backendWith(() => resolved("2026-12-20T08:00:00Z"));
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Mở lại ticket" }));
    expect(screen.getByLabelText("Lý do mở lại")).toHaveAttribute("maxlength", "300");
    const primary = within(screen.getByRole("main")).getAllByRole("button").filter((b) => b.classList.contains("bg-primary"));
    expect(primary.map((b) => b.textContent)).toEqual(["Gửi yêu cầu mở lại"]);
    await user.click(screen.getByRole("button", { name: "Hủy" }));
    expect(screen.queryByLabelText("Lý do mở lại")).toBeNull();
    expect(screen.getByRole("button", { name: "Mở lại ticket" })).toBeInTheDocument();
    expect(backend.calls.some((call) => call.method === "POST")).toBe(false);
  });
});

describe("the forms of the IT portal", () => {
  const backendOf = (ticket: unknown) =>
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => ticket,
      "POST /api/desk/tickets/INC-000123/notes": () => ({ ticket_number: "INC-000123", status: "in_progress" }),
    });

  it("will not send an empty note, puts the reason under the field and moves focus there", async () => {
    const backend = backendOf(deskTicket());
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    const field = await screen.findByLabelText("Nội dung ghi chú");
    const submit = screen.getByRole("button", { name: "Thêm ghi chú nội bộ" });
    expect(submit).toBeEnabled();
    await user.click(submit);
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription("Hãy nhập nội dung ghi chú nội bộ.");
    expect(field).toHaveFocus();
    expect(backend.calls.some((call) => call.method === "POST")).toBe(false);
  });

  it("checks the note when the user leaves a field they typed in and then emptied", async () => {
    backendOf(deskTicket());
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    const field = await screen.findByLabelText("Nội dung ghi chú");
    await user.click(field);
    await user.tab();
    expect(field).not.toHaveAttribute("aria-invalid");
    await user.type(field, "a");
    await user.clear(field);
    await user.tab();
    expect(field).toHaveAttribute("aria-invalid", "true");
  });

  it("sends the trimmed note and empties the field", async () => {
    const backend = backendOf(deskTicket());
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.type(await screen.findByLabelText("Nội dung ghi chú"), "  Đã gọi điện  ");
    await user.click(screen.getByRole("button", { name: "Thêm ghi chú nội bộ" }));
    await waitFor(() => expect(backend.calls.find((c) => c.method === "POST")?.body).toEqual({ text: "Đã gọi điện" }));
    await waitFor(() => expect(screen.getByLabelText("Nội dung ghi chú")).toHaveValue(""));
  });

  it("marks the optional fields as optional and the required one not", async () => {
    backendOf(deskTicket({ status: "in_progress" }));
    renderApp("/desk/INC-000123");
    await screen.findByLabelText("Nội dung ghi chú");
    expect(screen.getByText("Ghi chú đổi trạng thái")).toHaveTextContent("(tùy chọn)");
    expect(screen.getByText("Nội dung ghi chú")).not.toHaveTextContent("(tùy chọn)");
  });

  it("blocks a button only while its request runs", async () => {
    let finish: (() => void) | undefined;
    const pending = new Promise<void>((resolve) => (finish = resolve));
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket(),
      "POST /api/desk/tickets/INC-000123/notes": () => pending.then(() => ({ ticket_number: "INC-000123", status: "in_progress" })),
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.type(await screen.findByLabelText("Nội dung ghi chú"), "x");
    const submit = screen.getByRole("button", { name: "Thêm ghi chú nội bộ" });
    await user.click(submit);
    await waitFor(() => expect(submit).toBeDisabled());
    finish!();
    await waitFor(() => expect(submit).toBeEnabled());
  });

  it("takes no claim or status change from a ticket that ended, but still takes a note", async () => {
    backendOf(deskTicket({ status: "closed" }));
    renderApp("/desk/INC-000123");
    await screen.findByLabelText("Nội dung ghi chú");
    expect(screen.queryByRole("button", { name: "Nhận ticket này" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Cập nhật trạng thái" })).toBeNull();
    expect(screen.getByText(/Ticket đã kết thúc/)).toBeInTheDocument();
  });

  it("shows the server's error at the top of the form", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "in_progress" }),
      "GET /api/desk/staff": () => [],
      "POST /api/desk/tickets/INC-000123/status": () => apiError(409, "invalid_ticket_transition", "Không thể chuyển trạng thái này."),
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    const form = await screen.findByRole("form", { name: "Đổi trạng thái" });
    await user.click(within(form).getByRole("button", { name: "Cập nhật trạng thái" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Không thể chuyển trạng thái này.");
  });

  it("changes the status with Enter in a field of the form", async () => {
    const backend = mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "in_progress" }),
      "POST /api/desk/tickets/INC-000123/status": () => ({ ticket_number: "INC-000123", status: "in_progress" }),
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.type(await screen.findByLabelText(/Ghi chú đổi trạng thái/), "Đã xong{Enter}");
    await waitFor(() => expect(backend.calls.find((c) => c.method === "POST")?.body).toEqual({ status: "pending_user", note: "Đã xong" }));
  });
});
