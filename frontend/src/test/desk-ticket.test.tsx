import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { deskTicket, myTicket } from "./fixtures";
import { employee, mockBackend, renderApp, staff } from "./harness";

beforeEach(() => window.localStorage.clear());

describe("the summary header of a ticket", () => {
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

  it("sends the trimmed note and empties the field", async () => {
    const backend = backendOf(deskTicket());
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.type(await screen.findByLabelText("Nội dung ghi chú"), "  Đã gọi điện  ");
    await user.click(screen.getByRole("button", { name: "Thêm ghi chú nội bộ" }));
    await waitFor(() => expect(backend.calls.find((c) => c.method === "POST")?.body).toEqual({ text: "Đã gọi điện" }));
    await waitFor(() => expect(screen.getByLabelText("Nội dung ghi chú")).toHaveValue(""));
  });

  it("takes no claim or status change from a ticket that ended, but still takes a note", async () => {
    backendOf(deskTicket({ status: "closed" }));
    renderApp("/desk/INC-000123");
    await screen.findByLabelText("Nội dung ghi chú");
    expect(screen.queryByRole("button", { name: "Nhận ticket này" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Cập nhật trạng thái" })).toBeNull();
    expect(screen.getByText(/Ticket đã kết thúc/)).toBeInTheDocument();
  });
});
