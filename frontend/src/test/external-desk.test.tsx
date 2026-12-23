import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { deskSummary, deskTicket, myTicket, ticketPage } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, staff, type Handler } from "./harness";

beforeEach(() => window.localStorage.clear());

const external = { ...staff, ticket_desk: "glpi" };
const URL_THERE = "https://tickets.example.test/front/ticket.form.php?id=41";

const posts = (calls: { method: string; path: string }[]) => calls.filter((call) => call.method === "POST");

const event = (event_type: string, payload: Record<string, unknown>, actor_type = "system") => ({
  event_type,
  actor_type,
  actor_id: null,
  payload,
  created_at: "2026-12-16T09:00:00Z",
});
const outside = (payload: Record<string, unknown> = {}) => ({ source: "external_desk", ...payload });

describe("the IT desk while another system is the ticket desk", () => {
  const backend = (overrides: Record<string, unknown> = {}, me = external) =>
    mockBackend({
      "GET /api/auth/me": () => me,
      "GET /api/desk/staff": () => [],
      "GET /api/desk/tickets/INC-000123": () =>
        deskTicket({
          status: "new",
          assignee_code: null,
          assignee_name: null,
          next_statuses: [],
          external_url: URL_THERE,
          external_assignee_name: "Lê Ngoài",
          ...overrides,
        }),
    });
  const notice = /Ticket được xử lý ở hệ thống ticket bên ngoài/;
  const forms = /Phân loại ticket|Nhận ticket|Thêm ghi chú|Bắt đầu xử lý|Cập nhật/;

  it("offers nothing that changes the ticket, and links to it over there", async () => {
    backend();
    renderApp("/desk/INC-000123");
    expect(await screen.findByText(notice)).toBeInTheDocument();
    const panel = screen.getByRole("complementary", { name: "Thuộc tính" });
    expect(within(panel).getByText("Người xử lý bên ngoài")).toBeInTheDocument();
    expect(screen.getAllByText("Lê Ngoài")).toHaveLength(2);
    expect(screen.queryAllByRole("button", { name: forms })).toHaveLength(0);
    expect(screen.queryByRole("textbox", { name: "Nội dung ghi chú" })).toBeNull();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.queryByText("Đánh dấu trùng")).toBeNull();
    const link = screen.getByRole("link", { name: /Mở ticket ở hệ thống bên ngoài/ });
    expect(link).toHaveAttribute("href", URL_THERE);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it.each(["javascript:alert(1)", "data:text/html,x", "/desk", null])("makes no link of %s", async (url) => {
    backend({ external_url: url });
    renderApp("/desk/INC-000123");
    await screen.findByText(notice);
    expect(screen.queryByRole("link", { name: /hệ thống bên ngoài/ })).toBeNull();
  });

  it("keeps every action while the desk is here", async () => {
    backend({ external_url: null, external_assignee_name: null }, staff);
    renderApp("/desk/INC-000123");
    expect(await screen.findByRole("textbox", { name: "Nội dung ghi chú" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /Phân loại/ }).length).toBeGreaterThan(0);
    expect(screen.queryByText(notice)).toBeNull();
  });

  it("says on the queue where the work is done", async () => {
    mockBackend({
      "GET /api/auth/me": () => external,
      "GET /api/desk/tickets": () => ticketPage([deskSummary()]),
    });
    renderApp("/desk");
    expect(await screen.findByText(notice)).toBeInTheDocument();
  });

  it("shows the reason when the server refuses a change", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/staff": () => [],
      "GET /api/desk/tickets/INC-000123": () => deskTicket({ assignee_code: null, assignee_name: null }),
      "POST /api/desk/tickets/INC-000123/notes": () =>
        apiError(403, "desk_is_external", "Ticket được xử lý ở hệ thống bên ngoài; ở đây chỉ để xem."),
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.type(await screen.findByRole("textbox", { name: "Nội dung ghi chú" }), "Ghi chú");
    await user.click(screen.getByRole("button", { name: "Thêm ghi chú nội bộ" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("ở đây chỉ để xem");
  });

  it("tells what came from outside apart from what the system did", async () => {
    backend({
      events: [
        event("status_changed", outside({ from: "new", to: "triaged" })),
        event("assigned", outside({ external_assignee: "Phạm Khách" })),
        event("assigned", outside()),
        event(
          "external_comment",
          outside({
            text: "Dòng một\nhttps://x.test <b>đậm</b>",
            author: "Lê Ngoài",
            written_at: "2026-12-16T01:30:00+07:00",
          }),
        ),
        event("requester_reply", { text: "Tôi đã thử lại" }, "employee"),
        event("sla_breached", {}),
      ],
    });
    renderApp("/desk/INC-000123");
    const items = within(await screen.findByRole("list", { name: "Dòng thời gian" })).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Từ hệ thống ticket bên ngoài");
    expect(items[0]).not.toHaveTextContent("Hệ thống");
    expect(items[1]).toHaveTextContent("Người xử lý mới ở hệ thống bên ngoài: Phạm Khách.");
    expect(items[2]).toHaveTextContent("Bỏ người xử lý.");
    expect(items[3]).toHaveTextContent("Lê Ngoài");
    expect(items[3]).toHaveTextContent("16/12/2026 01:30");
    const words = within(items[3]!).getByText(/Dòng một/);
    expect(words.textContent).toContain("Dòng một\nhttps://x.test <b>đậm</b>");
    expect(words).toHaveClass("whitespace-pre-wrap");
    expect(within(items[3]!).queryByRole("link")).toBeNull();
    expect(items[3]!.querySelector("b")).toBeNull();
    expect(items[4]).toHaveTextContent("Người yêu cầu");
    expect(items[4]).toHaveTextContent("Tôi đã thử lại");
    expect(items[5]).toHaveTextContent("Hệ thống");
  });
});

describe("answering on my own ticket", () => {
  const REPLY = "POST /api/tickets/INC-000123/reply";
  function backend(handlers: Record<string, Handler> = {}, ticket: () => Record<string, unknown> = () => ({})) {
    return mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () => myTicket({ status: "pending_user", can_reply: true, ...ticket() }),
      ...handlers,
    });
  }
  const box = () => screen.findByRole("textbox", { name: "Trả lời" });

  it("says IT is waiting, sends the trimmed words once and reloads the ticket", async () => {
    let status = "pending_user";
    const { calls } = backend(
      {
        [REPLY]: () => {
          status = "in_progress";
          return { ticket_number: "INC-000123", status, priority: "P2", assigned_group: "L1" };
        },
      },
      () => ({ status }),
    );
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    const field = await box();
    expect(screen.getByText("IT đang chờ bạn trả lời.")).toBeInTheDocument();
    expect(field).toHaveAttribute("maxlength", "1000");
    await user.type(field, "  Đã thử  ");
    expect(screen.getByText("10/1000 ký tự")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Gửi" }));

    await waitFor(() => expect(screen.queryByText("IT đang chờ bạn trả lời.")).toBeNull());
    expect(posts(calls)).toEqual([expect.objectContaining({ body: { text: "Đã thử" } })]);
    expect(field).toHaveValue("");
    expect(screen.getByRole("region", { name: "Thông báo" })).toHaveTextContent("Đã gửi trả lời");
  });

  it("does not send an empty answer", async () => {
    const { calls } = backend();
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.type(await box(), "   ");
    await user.click(screen.getByRole("button", { name: "Gửi" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Hãy nhập nội dung trả lời.");
    expect(posts(calls)).toHaveLength(0);
  });

  it("keeps the words when sending fails", async () => {
    backend({ [REPLY]: () => apiError(500, "internal", "Máy chủ gặp lỗi.") });
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.type(await box(), "Đã thử");
    await user.click(screen.getByRole("button", { name: "Gửi" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Máy chủ gặp lỗi.");
    expect(await box()).toHaveValue("Đã thử");
  });

  it("says the ticket ended, reloads it and leaves the words to copy", async () => {
    let ended = false;
    backend(
      {
        [REPLY]: () => {
          ended = true;
          return apiError(409, "ticket_not_open", "Ticket đã kết thúc xử lý nên không trả lời được.");
        },
      },
      () => (ended ? { status: "resolved", can_reply: false } : {}),
    );
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.type(await box(), "Đã thử");
    await user.click(screen.getByRole("button", { name: "Gửi" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Gửi" })).toBeNull());
    expect(screen.getByRole("alert")).toHaveTextContent("Ticket đã kết thúc xử lý");
    expect(await box()).toHaveValue("Đã thử");
    expect(await box()).toHaveAttribute("readonly");
    expect(screen.getByText("Đã giải quyết")).toBeInTheDocument();
  });

  it.each([
    [{ can_reply: false, status: "closed" }, false],
    [{ can_reply: true, status: "in_progress" }, true],
  ])("shows the box only when the server takes an answer: %o", async (ticket, shown) => {
    backend({}, () => ticket);
    renderApp("/tickets/INC-000123");
    await screen.findByRole("list", { name: "Dòng thời gian" });
    expect(screen.queryByRole("textbox", { name: "Trả lời" }) !== null).toBe(shown);
    expect(screen.queryByText("IT đang chờ bạn trả lời.")).toBeNull();
  });
});
