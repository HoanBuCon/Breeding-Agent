import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { deskSummary, deskTicket } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, staff, type Handler } from "./harness";

beforeEach(() => window.localStorage.clear());

const NUMBER = "INC-000123";
const done = { ticket_number: NUMBER, status: "in_progress" };

function deskBackend(ticket: unknown, posts: Record<string, Handler> = {}, user: unknown = staff) {
  return mockBackend({
    "GET /api/auth/me": () => user,
    "GET /api/desk/tickets/INC-000123": () => ticket,
    "POST /api/desk/tickets/INC-000123/status": () => done,
    "POST /api/desk/tickets/INC-000123/claim": () => done,
    "POST /api/desk/tickets/INC-000123/triage": () => done,
    "POST /api/desk/tickets/INC-000123/notes": () => done,
    "POST /api/desk/tickets/INC-000123/assign": () => done,
    ...staffList,
    ...posts,
  });
}

const STAFF_LIST = [
  { code: "NV0100", name: "Nhân viên IT", role: "it_agent" },
  { code: "NV0101", name: "Trần Văn An", role: "it_agent" },
  { code: "NV0102", name: "Lê Thị Bình", role: "it_admin" },
];
const staffList: Record<string, Handler> = { "GET /api/desk/staff": () => STAFF_LIST };

const posts = (backend: ReturnType<typeof mockBackend>) => backend.calls.filter((call) => call.method === "POST");
const toasts = () => within(screen.getByRole("region", { name: "Thông báo" }));

async function chooseStatus(user: ReturnType<typeof userEvent.setup>, value: string, note?: string) {
  await user.selectOptions(await screen.findByLabelText("Trạng thái mới"), value);
  if (note) {
    await user.click(screen.getByLabelText(/Ghi chú đổi trạng thái/));
    await user.paste(note);
  }
  await user.click(
    within(screen.getByRole("form", { name: "Đổi trạng thái" })).getByRole("button", { name: "Cập nhật trạng thái" }),
  );
}

describe("a move that cannot be undone", () => {
  it.each([
    ["closed", "Đóng ticket INC-000123?", "Đóng ticket", /Ticket đã đóng không mở lại được.*tạo ticket mới/],
    ["cancelled", "Hủy ticket INC-000123?", "Hủy ticket", /Ticket đã hủy không mở lại được.*tạo ticket mới/],
  ])(
    "asks first for %s, names the action and the ticket, and sends once on confirming",
    async (status, title, confirm, consequence) => {
      const backend = deskBackend(deskTicket());
      const user = userEvent.setup();
      renderApp("/desk/INC-000123");
      await chooseStatus(user, status, "Đã báo người yêu cầu");

      const dialog = await screen.findByRole("dialog", { name: title });
      expect(dialog).toHaveTextContent(consequence);
      expect(within(dialog).getByText("Đã báo người yêu cầu")).toBeInTheDocument();
      expect(posts(backend)).toHaveLength(0);

      await user.click(within(dialog).getByRole("button", { name: confirm }));
      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
      expect(posts(backend)).toHaveLength(1);
      expect(posts(backend)[0]?.body).toEqual({ status, note: "Đã báo người yêu cầu" });
    },
  );

  it("sends nothing and keeps what was typed when IT goes back", async () => {
    const backend = deskBackend(deskTicket());
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await chooseStatus(user, "closed", "Giữ lại");
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Quay lại" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts(backend)).toHaveLength(0);
    expect(screen.getByLabelText(/Ghi chú đổi trạng thái/)).toHaveValue("Giữ lại");
    expect(screen.getByLabelText("Trạng thái mới")).toHaveValue("closed");
  });

  it("cannot be confirmed twice while the request runs", async () => {
    let finish!: () => void;
    const pending = new Promise<void>((resolve) => (finish = resolve));
    const backend = deskBackend(deskTicket(), {
      "POST /api/desk/tickets/INC-000123/status": () => pending.then(() => done),
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await chooseStatus(user, "closed");
    const confirm = within(await screen.findByRole("dialog")).getByRole("button", { name: "Đóng ticket" });
    await user.click(confirm);
    await waitFor(() => expect(confirm).toBeDisabled());
    await user.click(confirm);
    finish();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts(backend)).toHaveLength(1);
  });

  it("closes the dialog on a server error, shows the error at the form and keeps the data", async () => {
    deskBackend(deskTicket(), {
      "POST /api/desk/tickets/INC-000123/status": () =>
        apiError(409, "invalid_ticket_transition", "Không thể chuyển trạng thái này."),
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await chooseStatus(user, "closed", "Ghi chú giữ");
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Đóng ticket" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const form = screen.getByRole("form", { name: "Đổi trạng thái" });
    expect(within(form).getByRole("alert")).toHaveTextContent("Không thể chuyển trạng thái này.");
    expect(within(form).getByLabelText(/Ghi chú đổi trạng thái/)).toHaveValue("Ghi chú giữ");
    expect(screen.queryByRole("region", { name: "Thông báo" })?.querySelector("[data-toast]") ?? null).toBeNull();
  });

  it("offers only the statuses the server accepts, and starts on the first", async () => {
    const backend = deskBackend(deskTicket({ status: "triaged", next_statuses: ["in_progress", "cancelled"] }));
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    const select = await screen.findByLabelText("Trạng thái mới");
    expect(
      within(select)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Đang xử lý", "Đã hủy"]);
    await user.click(screen.getByRole("button", { name: "Cập nhật trạng thái" }));
    await waitFor(() => expect(posts(backend)[0]?.body).toMatchObject({ status: "in_progress" }));
  });

  it("updates other statuses at once, without a dialog", async () => {
    const backend = deskBackend(deskTicket());
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await chooseStatus(user, "resolved");
    await waitFor(() => expect(posts(backend)).toHaveLength(1));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("the result of an IT action", () => {
  async function toastAfter(ticket: unknown, act: (user: ReturnType<typeof userEvent.setup>) => Promise<void>) {
    deskBackend(ticket);
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await screen.findByLabelText("Nội dung ghi chú");
    await act(user);
  }

  it("says the ticket was claimed, once, from the button of the panel", async () => {
    await toastAfter(deskTicket({ assignee_code: null, assignee_name: null }), (user) =>
      user.click(screen.getByRole("button", { name: "Nhận ticket này" })),
    );
    await waitFor(() => expect(toasts().getAllByText("Đã nhận ticket INC-000123.")).toHaveLength(1));
  });

  it("says the ticket was claimed, once, from the button of the header", async () => {
    await toastAfter(deskTicket({ assignee_code: null, assignee_name: null }), (user) =>
      user.click(screen.getByRole("button", { name: "Nhận ticket" })),
    );
    await waitFor(() => expect(toasts().getAllByText("Đã nhận ticket INC-000123.")).toHaveLength(1));
  });

  it("says the work started, once, from the header", async () => {
    await toastAfter(deskTicket({ status: "triaged" }), (user) =>
      user.click(screen.getByRole("button", { name: "Bắt đầu xử lý" })),
    );
    await waitFor(() =>
      expect(toasts().getAllByText("Đã chuyển ticket INC-000123 sang trạng thái đang xử lý.")).toHaveLength(1),
    );
  });

  it("names the priority that was confirmed", async () => {
    await toastAfter(deskTicket({ status: "new" }), (user) =>
      user.click(screen.getByRole("button", { name: /Xác nhận ưu tiên P2/ })),
    );
    await waitFor(() => expect(toasts().getAllByText("Đã xác nhận ưu tiên P2 cho ticket INC-000123.")).toHaveLength(1));
  });

  it("names the status that was set", async () => {
    await toastAfter(deskTicket(), async (user) => {
      await user.selectOptions(screen.getByLabelText("Trạng thái mới"), "pending_user");
      await user.click(
        within(screen.getByRole("form", { name: "Đổi trạng thái" })).getByRole("button", {
          name: "Cập nhật trạng thái",
        }),
      );
    });
    await waitFor(() =>
      expect(toasts().getAllByText("Đã chuyển ticket INC-000123 sang trạng thái chờ người yêu cầu.")).toHaveLength(1),
    );
  });

  it("says the note was added", async () => {
    await toastAfter(deskTicket(), async (user) => {
      await user.type(screen.getByLabelText("Nội dung ghi chú"), "Đã gọi");
      await user.click(screen.getByRole("button", { name: "Thêm ghi chú nội bộ" }));
    });
    await waitFor(() => expect(toasts().getAllByText("Đã thêm ghi chú nội bộ vào ticket INC-000123.")).toHaveLength(1));
  });

  it("shows a failure inline and raises no toast", async () => {
    deskBackend(deskTicket({ assignee_code: null, assignee_name: null }), {
      "POST /api/desk/tickets/INC-000123/claim": () => apiError(409, "already_assigned", "Ticket đã có người nhận."),
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Nhận ticket này" }));
    expect((await screen.findAllByRole("alert"))[0]).toHaveTextContent("Ticket đã có người nhận.");
    expect(document.querySelector("[data-toast]")).toBeNull();
  });
});

describe("the queue table", () => {
  const long = "Nguyễn Thị Phương Thảo Trần Văn Hoàng Minh Khôi Anh";

  it("cuts long names and keeps the full name for a screen reader and for the row tooltip", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ({
        items: [deskSummary({ requester_name: long, assignee_name: `${long} IT` })],
        total: 1,
      }),
    });
    renderApp("/desk");
    const table = await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    const requester = within(table).getByText(long);
    expect(requester).toHaveClass("truncate", "max-w-26");
    expect(within(table).getByText(`${long} IT`)).toHaveClass("truncate", "max-w-26");
    expect(table.querySelector("table")).toHaveClass("[&_td]:px-2");
    expect(within(table).getAllByRole("columnheader")).toHaveLength(9);
  });

  it("opens the tooltip of the row link on focus with the title and both people", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ({
        items: [deskSummary({ requester_name: "An", assignee_name: null })],
        total: 1,
      }),
    });
    renderApp("/desk");
    const link = await screen.findByRole("link", { name: NUMBER });
    act(() => link.focus());
    expect(
      (await screen.findAllByText("Không vào được VPN từ nhà. Người yêu cầu: An. Người xử lý: Chưa nhận.")).length,
    ).toBeGreaterThan(0);
  });
});

describe("giving a ticket to someone", () => {
  const form = () => screen.findByRole("form", { name: "Giao ticket cho nhân viên IT" });
  const assignPosts = (backend: ReturnType<typeof mockBackend>) =>
    posts(backend).filter((call) => call.path.endsWith("/assign"));

  it("lists IT staff, marks the signed-in user and the holder, and sends the chosen code once", async () => {
    const backend = deskBackend(deskTicket({ assignee_code: "NV0100", assignee_name: "Nhân viên IT" }));
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    const select = within(await form()).getByLabelText("Giao cho");
    expect(
      within(select)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual([
      "Chọn nhân viên IT",
      "Nhân viên IT (NV0100) - bạn, đang giữ",
      "Trần Văn An (NV0101)",
      "Lê Thị Bình (NV0102)",
    ]);
    await user.selectOptions(select, "NV0101");
    await user.click(within(await form()).getByRole("button", { name: "Giao ticket" }));
    await waitFor(() => expect(assignPosts(backend)).toHaveLength(1));
    expect(assignPosts(backend)[0]?.body).toEqual({ employee_code: "NV0101" });
    await waitFor(() => expect(toasts().getAllByText("Đã giao ticket INC-000123 cho Trần Văn An.")).toHaveLength(1));
    expect(screen.getByLabelText("Giao cho")).toHaveValue("");
  });

  it("will not send without a choice, says so at the field and moves focus there", async () => {
    const backend = deskBackend(deskTicket());
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.click(within(await form()).getByRole("button", { name: "Giao ticket" }));
    const select = screen.getByLabelText("Giao cho");
    expect(select).toHaveAttribute("aria-invalid", "true");
    expect(select).toHaveAccessibleDescription("Hãy chọn nhân viên IT.");
    expect(select).toHaveFocus();
    expect(assignPosts(backend)).toHaveLength(0);
  });

  it("will not give a ticket to the person who already holds it", async () => {
    const backend = deskBackend(
      deskTicket({ assignee_code: "NV0101", assignee_name: "Trần Văn An" }),
      {},
      { ...staff, role: "it_admin" },
    );
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.selectOptions(within(await form()).getByLabelText("Giao cho"), "NV0101");
    await user.click(screen.getByRole("button", { name: "Giao ticket" }));
    expect(screen.getByLabelText("Giao cho")).toHaveAccessibleDescription(
      "Ticket đang do người này giữ. Hãy chọn người khác.",
    );
    expect(assignPosts(backend)).toHaveLength(0);
  });

  it("offers to take a ticket only while nobody holds it", async () => {
    deskBackend(deskTicket({ assignee_code: "NV0100", assignee_name: "Nhân viên IT" }));
    renderApp("/desk/INC-000123");
    await form();
    expect(screen.queryByRole("button", { name: /^Nhận ticket/ })).toBeNull();
  });

  it("offers it to anyone in IT for a ticket nobody holds", async () => {
    deskBackend(deskTicket({ assignee_code: null, assignee_name: null }));
    renderApp("/desk/INC-000123");
    expect(await form()).toBeInTheDocument();
  });

  it("tells an agent who holds a colleague's ticket and who can move it, and offers no form", async () => {
    const backend = deskBackend(deskTicket({ assignee_code: "NV0101", assignee_name: "Trần Văn An" }));
    renderApp("/desk/INC-000123");
    expect(
      await screen.findByText("Ticket đang do Trần Văn An giữ. Chỉ Trần Văn An hoặc quản trị IT giao lại được."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Giao ticket cho nhân viên IT" })).toBeNull();
    expect(backend.calls.some((call) => call.path === "/api/desk/staff")).toBe(false);
  });

  it("lets the IT admin move a colleague's ticket", async () => {
    const backend = deskBackend(
      deskTicket({ assignee_code: "NV0101", assignee_name: "Trần Văn An" }),
      {},
      { ...staff, employee_code: "NV0102", role: "it_admin" },
    );
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.selectOptions(within(await form()).getByLabelText("Giao cho"), "NV0100");
    await user.click(screen.getByRole("button", { name: "Giao ticket" }));
    await waitFor(() => expect(assignPosts(backend)[0]?.body).toEqual({ employee_code: "NV0100" }));
  });

  it("offers nothing for a ticket that ended", async () => {
    const backend = deskBackend(deskTicket({ status: "closed" }));
    renderApp("/desk/INC-000123");
    await screen.findByText(/Ticket đã kết thúc/);
    expect(screen.queryByRole("form", { name: "Giao ticket cho nhân viên IT" })).toBeNull();
    expect(backend.calls.some((call) => call.path === "/api/desk/staff")).toBe(false);
  });

  it("shows a state of its own while the list loads, and another with a retry when it fails", async () => {
    let attempt = 0;
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    deskBackend(deskTicket(), {
      "GET /api/desk/staff": async () => {
        attempt++;
        await gate;
        return attempt === 1 ? apiError(500, "internal_error", "Sự cố máy chủ.") : STAFF_LIST;
      },
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    expect(await screen.findByText("Đang tải danh sách nhân viên IT...")).toBeInTheDocument();
    release();
    const alert = await screen.findByText(/Không tải được danh sách nhân viên IT. Sự cố máy chủ./);
    expect(alert).toHaveAttribute("role", "alert");
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await form()).toBeInTheDocument();
    expect(screen.queryByText(/Không tải được danh sách/)).toBeNull();
  });

  it("shows a refusal of the server inline, keeps the choice and raises no toast", async () => {
    deskBackend(deskTicket(), {
      "POST /api/desk/tickets/INC-000123/assign": () =>
        apiError(409, "already_assigned", "Ticket đã có người nhận xử lý."),
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.selectOptions(within(await form()).getByLabelText("Giao cho"), "NV0101");
    await user.click(screen.getByRole("button", { name: "Giao ticket" }));
    expect(await within(await form()).findByRole("alert")).toHaveTextContent("Ticket đã có người nhận xử lý.");
    expect(screen.getByLabelText("Giao cho")).toHaveValue("NV0101");
    expect(document.querySelector("[data-toast]")).toBeNull();
  });

  it("adds no primary button below the header, where the one primary action of the page stays", async () => {
    deskBackend(deskTicket({ status: "new" }));
    renderApp("/desk/INC-000123");
    await form();
    const buttons = within(screen.getByRole("main")).getAllByRole("button");
    const primary = buttons.filter((button) => button.classList.contains("bg-primary"));
    expect(primary).toHaveLength(1);
    expect(primary[0]?.closest("header")).not.toBeNull();
  });
});

describe("cancelling a new ticket", () => {
  const fresh = (overrides: Record<string, unknown> = {}) =>
    deskTicket({ status: "new", priority_confirmed: false, next_statuses: ["cancelled"], ...overrides });

  it("asks first, then sends the cancellation with the reason", async () => {
    const backend = deskBackend(fresh());
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    const form = await screen.findByRole("form", { name: "Hủy ticket" });
    expect(within(form).queryByRole("combobox")).toBeNull();
    await user.click(within(form).getByLabelText(/Lý do hủy/));
    await user.paste("Trùng ticket INC-000100");
    await user.click(within(form).getByRole("button", { name: "Hủy ticket" }));

    const dialog = await screen.findByRole("dialog", { name: "Hủy ticket INC-000123?" });
    expect(posts(backend)).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "Hủy ticket" }));
    await waitFor(() => expect(posts(backend)).toHaveLength(1));
    expect(posts(backend)[0]?.body).toEqual({ status: "cancelled", note: "Trùng ticket INC-000100" });
  });

  it.each([
    ["the server offers no move", fresh({ next_statuses: [] })],
    ["the ticket has ended", deskTicket({ status: "cancelled", next_statuses: [] })],
  ])("is not offered when %s", async (_case, ticket) => {
    deskBackend(ticket);
    renderApp("/desk/INC-000123");
    await screen.findByRole("heading", { name: "Thao tác" });
    expect(screen.queryByRole("button", { name: "Hủy ticket" })).toBeNull();
  });

  it("is not reachable by an employee outside IT", async () => {
    deskBackend(fresh(), {}, employee);
    renderApp("/desk/INC-000123");
    await screen.findByText("Khu vực này chỉ dành cho nhân viên IT.");
    expect(screen.queryByRole("button", { name: "Hủy ticket" })).toBeNull();
  });
});

describe("the requester's own words", () => {
  it("shows them to IT, and no empty box when there was no conversation", async () => {
    deskBackend(deskTicket());
    const { unmount } = renderApp("/desk/INC-000123");
    expect(await screen.findByRole("region", { name: "Lời người yêu cầu" })).toHaveTextContent(
      "VPN của em không vào được từ sáng",
    );
    unmount();

    deskBackend(deskTicket({ requester_messages: [] }));
    renderApp("/desk/INC-000123");
    await screen.findByText("Mô tả");
    expect(screen.queryByRole("region", { name: "Lời người yêu cầu" })).toBeNull();
  });
});
