import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { deskTicket, myTicket } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, staff } from "./harness";

beforeEach(() => window.localStorage.clear());

describe("desk actions", () => {
  it("gives every field a visible label", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "new", next_statuses: ["cancelled"] }),
    });
    renderApp("/desk/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    for (const label of ["Ưu tiên", "Ghi chú phân loại (tùy chọn)", "Lý do hủy (tùy chọn)", "Nội dung ghi chú"]) {
      const field = screen.getByLabelText(label);
      const visible = document.querySelector(`label[for="${field.id}"]`);
      expect(visible, label).not.toBeNull();
      expect(field).not.toHaveAttribute("aria-label");
    }
    const headings = (level: number) => screen.getAllByRole("heading", { level }).map((h) => h.textContent);
    expect(headings(2)).toEqual([
      "Lời người yêu cầu trong hội thoại (nguyên văn)",
      "Mô tả",
      "Thao tác",
      "Lịch sử và ghi chú nội bộ",
    ]);
    expect(headings(3)).toEqual([
      "Phân loại và xác nhận ưu tiên",
      "Hủy ticket",
      "Người xử lý",
      "Chuyển nhóm xử lý",
      "Đánh dấu trùng",
    ]);
  });

  it("has one primary button on the whole page, the next step in the header, and none in the side panel", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "new" }),
    });
    renderApp("/desk/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    const primary = within(screen.getByRole("main"))
      .getAllByRole("button")
      .filter((b) => b.classList.contains("bg-primary"));
    expect(primary.map((b) => b.textContent)).toEqual(["Phân loại ticket"]);
    expect(primary[0]!.closest("header")).not.toBeNull();
  });

  it("makes the status form the primary step of a ticket already being worked on", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket() });
    renderApp("/desk/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    const primary = within(screen.getByRole("main"))
      .getAllByRole("button")
      .filter((b) => b.classList.contains("bg-primary"));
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

describe("the summary header of a ticket", () => {
  it("holds code, subject, status, priority, SLA, requester, assignee and the next step of IT", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-16T20:00:00Z"));
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () =>
        deskTicket({ status: "triaged", sla_resolve_due: "2026-12-17T08:00:00Z", created_at: "2026-12-16T08:00:00Z" }),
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
    expect(
      within(header)
        .getAllByRole("button")
        .filter((b) => b.classList.contains("bg-primary"))
        .map((b) => b.textContent),
    ).toEqual(["Bắt đầu xử lý"]);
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
    await waitFor(() =>
      expect(backend.calls.find((c) => c.method === "POST")?.body).toEqual({ status: "in_progress" }),
    );
  });

  it("offers to claim a ticket nobody holds, and the triage first for a new one", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () =>
        deskTicket({ status: "in_progress", assignee_code: null, assignee_name: null }),
    });
    renderApp("/desk/INC-000123");
    const header = (await screen.findByRole("heading", { level: 1 })).closest("header")!;
    expect(within(header).getByRole("button", { name: "Nhận ticket" })).toBeInTheDocument();
    expect(header).toHaveTextContent("Người xử lý: Chưa nhận");
  });

  it("has no primary action for a ticket that waits for an approval", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "pending_approval" }),
    });
    renderApp("/desk/INC-000123");
    const header = (await screen.findByRole("heading", { level: 1 })).closest("header")!;
    expect(within(header).queryAllByRole("button")).toHaveLength(0);
  });

  it("moves focus to the form the primary action points at", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "new" }),
    });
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
    {
      event_type: "created",
      actor_type: "agent",
      payload: { status: "new", priority: "P2" },
      created_at: "2026-12-16T08:00:00Z",
    },
    { event_type: "assigned", actor_type: "staff", payload: { assignee_id: 7 }, created_at: "2026-12-16T09:00:00Z" },
    {
      event_type: "status_changed",
      actor_type: "staff",
      payload: { from: "new", to: "triaged", note: "Đã gọi lại" },
      created_at: "2026-12-16T10:00:00Z",
    },
    {
      event_type: "comment",
      actor_type: "staff",
      payload: { text: "Xác minh bằng điện thoại" },
      created_at: "2026-12-16T11:00:00Z",
    },
    {
      event_type: "auto_closed",
      actor_type: "system",
      payload: { after_working_days: 3, deadline: "2026-12-20" },
      created_at: "2026-12-17T08:00:00Z",
    },
    {
      event_type: "reopened",
      actor_type: "employee",
      payload: { reason: "Vẫn lỗi" },
      created_at: "2026-12-17T09:00:00Z",
    },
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
    for (const raw of ["assignee_id", "status_changed", "after_working_days", "deadline", "triaged"])
      expect(list).not.toHaveTextContent(raw);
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
      "POST /api/desk/tickets/INC-000123/notes": () =>
        pending.then(() => ({ ticket_number: "INC-000123", status: "in_progress" })),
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
      "POST /api/desk/tickets/INC-000123/status": () =>
        apiError(409, "invalid_ticket_transition", "Không thể chuyển trạng thái này."),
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
    await waitFor(() =>
      expect(backend.calls.find((c) => c.method === "POST")?.body).toEqual({ status: "pending_user", note: "Đã xong" }),
    );
  });
});
