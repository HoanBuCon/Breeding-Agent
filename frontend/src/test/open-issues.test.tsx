import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { lazy, Suspense } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { SafeMarkdown } from "@/components/SafeMarkdown";
import { noticeFromEvent } from "@/features/chat/events";
import { NoticeCard } from "@/features/chat/Notices";
import { handoffReasonText } from "@/lib/format";
import { describeEvent } from "@/lib/timeline";
import { approvalDetail, deskTicket, messagePage } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, staff, type Handler } from "./harness";

afterEach(() => vi.restoreAllMocks());

const WHEN = "2026-12-16T08:00:00Z";
const NEVER_ENDING: Handler = () => new Response(new ReadableStream(), { status: 200 });
const conversation = {
  public_id: "c1",
  status: "active",
  identity_level: "unverified",
  started_at: WHEN,
  awaiting_otp: false,
  last_event_id: 0,
  first_unreported_event_id: null,
};
const message = (seq: number, role: "user" | "assistant", content: string) => ({ seq, role, content, created_at: WHEN, citations: [] });

const chatHandlers = (me: Handler, items: readonly unknown[] = []): Record<string, Handler> => ({
  "GET /api/auth/me": me,
  "GET /api/conversations": () => [],
  "GET /api/conversations/c1": () => conversation,
  "GET /api/conversations/c1/messages": () => messagePage(items),
  "GET /api/conversations/c1/events": NEVER_ENDING,
});

describe("an account held to a password change", () => {
  const held = { ...employee, must_change_password: true };

  it.each(["/chat", "/chat/c1", "/khong-co-trang-nay"])("is taken from %s to the change page, asking for no conversation", async (path) => {
    const backend = mockBackend(chatHandlers(() => held));
    renderApp(path);
    expect(await screen.findByRole("heading", { level: 1, name: "Đổi mật khẩu" })).toBeInTheDocument();
    expect(backend.calls.some((call) => call.path.startsWith("/api/conversations"))).toBe(false);
  });

  it("can still sign out from there", async () => {
    const backend = mockBackend({ ...chatHandlers(() => held), "POST /api/auth/logout": () => ({}) });
    const user = userEvent.setup();
    renderApp("/chat");
    await screen.findByRole("heading", { level: 1, name: "Đổi mật khẩu" });
    await user.click(screen.getByRole("button", { name: /Tài khoản/ }));
    await user.click(await screen.findByRole("menuitem", { name: "Đăng xuất" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Đăng nhập" })).toBeInTheDocument();
    expect(backend.calls.some((call) => call.path === "/api/auth/logout")).toBe(true);
  });

  it("is back on the home page after the change", async () => {
    let current = held;
    mockBackend({
      ...chatHandlers(() => current),
      "POST /api/auth/change-password": () => (current = { ...employee, must_change_password: false }),
    });
    const user = userEvent.setup();
    renderApp("/chat");
    await user.type(await screen.findByLabelText("Mật khẩu hiện tại"), "mat-khau-tam-123");
    await user.type(screen.getByLabelText("Mật khẩu mới"), "Mat-khau-moi-4567");
    await user.type(screen.getByLabelText("Nhập lại mật khẩu mới"), "Mat-khau-moi-4567");
    await user.click(screen.getByRole("button", { name: "Đổi mật khẩu" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Bạn đang cần IT giúp việc gì?" })).toBeInTheDocument();
  });

  it("leaves a visitor in the chat", async () => {
    mockBackend({ "GET /api/auth/me": () => apiError(401, "unauthorized", "Chưa đăng nhập") });
    renderApp("/chat");
    expect(await screen.findByRole("button", { name: "Bắt đầu hội thoại" })).toBeInTheDocument();
  });
});

function show(text: string, linkTickets = true) {
  return render(
    <MemoryRouter>
      <SafeMarkdown text={text} linkTickets={linkTickets} />
    </MemoryRouter>,
  );
}
const hrefs = (container: HTMLElement) => [...container.querySelectorAll("a")].map((link) => link.getAttribute("href"));

describe("ticket numbers in an answer", () => {
  it("become links in brackets, at the end of a sentence, in bold, lists and headings", () => {
    const { container } = show(
      "Số ticket là INC-000001. Xem (REQ-000002) và **INQ-000003**, INC-000004\n\n- INC-000005\n\n## REQ-000006\n\n> INC-000007",
    );
    expect(hrefs(container)).toEqual(
      ["INC-000001", "REQ-000002", "INQ-000003", "INC-000004", "INC-000005", "REQ-000006", "INC-000007"].map((n) => `/tickets/${n}`),
    );
    expect(container.textContent).toContain("(REQ-000002)");
    expect(container.textContent).toContain("INC-000001.");
  });

  it("stay as text in code, in longer codes and with another width or prefix", () => {
    const { container } = show(
      "`INC-000001`\n\n```\nREQ-000002\n```\n\nINC-0000031 XINC-000004 INC-00005 INC-000006-A APR-000007 INC-000008_b mãINC-000009",
    );
    expect(hrefs(container)).toEqual([]);
    expect(container.querySelector("code")?.textContent).toBe("INC-000001");
  });

  it("never nest inside a link the answer already has, nor revive a refused one", () => {
    const { container } = show("[**INC-000001** đây](/tickets/INC-000001) [INC-000002](https://evil.example)");
    expect(hrefs(container)).toEqual(["/tickets/INC-000001"]);
    expect(container.querySelector("a a")).toBeNull();
  });

  it("keep raw HTML as text and citations as labels", () => {
    const { container } = show('<b>INC-000001</b> [KB-023#2] INC-000002');
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelectorAll("[data-citation]")).toHaveLength(1);
    expect(hrefs(container)).toContain("/tickets/INC-000002");
  });

  it("are left alone unless asked for", () => {
    expect(hrefs(show("INC-000001", false).container)).toEqual([]);
    const byDefault = render(
      <MemoryRouter>
        <SafeMarkdown text="INC-000002" />
      </MemoryRouter>,
    );
    expect(hrefs(byDefault.container)).toEqual([]);
  });

  const items = [message(1, "user", "Ticket INC-000001 của tôi sao rồi?"), message(2, "assistant", "Ticket INC-000001 đang xử lý.")];

  it("link from the loaded history, in the assistant's message only, for a signed-in reader", async () => {
    mockBackend(chatHandlers(() => employee, items));
    renderApp("/chat/c1");
    const link = await screen.findByRole("link", { name: "INC-000001" });
    expect(link).toHaveAttribute("href", "/tickets/INC-000001");
    expect(link.closest("[data-message]")).toHaveAttribute("data-message", "assistant");
    expect(screen.getAllByRole("link", { name: "INC-000001" })).toHaveLength(1);
  });

  it("do not link for a visitor, who has no ticket page", async () => {
    mockBackend(chatHandlers(() => apiError(401, "unauthorized", "Chưa đăng nhập"), items));
    renderApp("/chat/c1");
    await screen.findByText("Ticket INC-000001 đang xử lý.");
    expect(screen.queryByRole("link", { name: "INC-000001" })).toBeNull();
  });
});

describe("a page whose file is gone after a rebuild", () => {
  function fail(error: Error) {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const reload = vi.fn();
    vi.stubGlobal("location", { ...window.location, reload });
    const Page = lazy(() => Promise.reject(error));
    render(
      <ErrorBoundary>
        <Suspense fallback={null}>
          <Page />
        </Suspense>
      </ErrorBoundary>,
    );
    return reload;
  }
  afterEach(() => vi.unstubAllGlobals());

  it.each([
    "Failed to fetch dynamically imported module: http://localhost/assets/Desk-abc.js",
    "error loading dynamically imported module",
    "Importing a module script failed.",
    "'text/html' is not a valid JavaScript MIME type.",
    "Unable to preload CSS for /assets/Desk-abc.css",
  ])("reloads once per press, and not on its own: %s", async (text) => {
    const reload = fail(new TypeError(text));
    const user = userEvent.setup();
    expect(await screen.findByRole("alert")).toHaveTextContent("ứng dụng vừa được cập nhật");
    expect(reload).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("does not reload for another error", async () => {
    const reload = fail(new Error("boom"));
    const user = userEvent.setup();
    await screen.findByRole("alert");
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(reload).not.toHaveBeenCalled();
  });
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

/** True when the browser would ask before closing the tab. */
function closingIsBlocked(): boolean {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
}

describe("leaving with something typed and not sent", () => {
  // The desk page is loaded on first visit, which can take more than the default second on a busy machine.
  const onDesk = (label: string | RegExp) => screen.findByLabelText(label, {}, { timeout: 4000 });
  const desk = (overrides: Record<string, unknown> = {}) =>
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket(overrides),
      "GET /api/desk/staff": () => [{ code: "NV0101", name: "Trần Văn An", role: "it_agent" }],
      "POST /api/desk/tickets/INC-000123/notes": () => ({ ticket_number: "INC-000123", status: "in_progress" }),
    });

  it.each([
    ["Nội dung ghi chú", {}],
    [/Ghi chú đổi trạng thái/, {}],
    ["Lý do chuyển nhóm", {}],
    ["Số ticket gốc", {}],
    [/Ghi chú phân loại/, { status: "new", next_statuses: ["cancelled"] }],
  ])("warns for the text field %s of a desk ticket, until it is emptied", async (label, overrides) => {
    desk(overrides);
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    const field = await onDesk(label);
    expect(closingIsBlocked()).toBe(false);
    await user.type(field, "abc");
    expect(closingIsBlocked()).toBe(true);
    await user.clear(field);
    expect(closingIsBlocked()).toBe(false);
  });

  it("warns for a person chosen but not yet assigned", async () => {
    desk();
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.selectOptions(await onDesk("Giao cho"), "NV0101");
    expect(closingIsBlocked()).toBe(true);
  });

  it("warns for a priority changed but not confirmed", async () => {
    desk({ status: "new", next_statuses: ["cancelled"] });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    const field = await onDesk("Ưu tiên");
    expect(closingIsBlocked()).toBe(false);
    await user.selectOptions(field, "P1");
    expect(closingIsBlocked()).toBe(true);
  });

  it("stops warning once the note is sent", async () => {
    desk();
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.type(await onDesk("Nội dung ghi chú"), "abc");
    await user.click(screen.getByRole("button", { name: "Thêm ghi chú nội bộ" }));
    await waitFor(() => expect(closingIsBlocked()).toBe(false));
  });

  it("warns for a decision note, and not after the decision is recorded", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => approvalDetail,
      "POST /api/approvals/APR-000045/decision": () => ({ approval_status: "executed", ticket_number: "INC-000123", ticket_status: "triaged" }),
    });
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    const note = await screen.findByLabelText(/Ghi chú quyết định/);
    expect(closingIsBlocked()).toBe(false);
    await user.type(note, "Đồng ý");
    expect(closingIsBlocked()).toBe(true);
    await user.click(within(screen.getByRole("main")).getByRole("button", { name: "Phê duyệt yêu cầu" }));
    await screen.findByText(/Đã ghi quyết định:/);
    expect(closingIsBlocked()).toBe(false);
  });
});

describe("server codes are not shown to people", () => {
  const event = (event_type: Parameters<typeof describeEvent>[0]["event_type"], reason: string) =>
    describeEvent({ event_type, actor_type: "system", payload: { reason } }).notes[0]?.text;

  it("words the reason of a handoff, keeps a sentence and hides an unknown code", () => {
    expect(event("escalated", "llm_error")).toBe("Hệ thống AI gặp lỗi");
    expect(handoffReasonText("brand_new_code")).toBe("Không rõ");
    expect(event("escalated", "Người dùng cần người thật")).toBe("Người dùng cần người thật");
    expect(event("reopened", "still_broken")).toBe("still_broken");
  });

  it("words why an approved request was not carried out, in the history and in the chat", () => {
    expect(event("approval_decided", "beneficiary_inactive")).toBe("Điều kiện thực hiện không còn hợp lệ.");
    const notice = noticeFromEvent({
      id: "1",
      name: "approval_decided",
      data: { approval_number: "APR-000045", outcome: "execution_failed", reason: "beneficiary_inactive" },
    });
    expect(notice).toMatchObject({ detail: "Điều kiện thực hiện không còn hợp lệ." });
  });
});

describe("a ticket status notice", () => {
  const card = (data: Record<string, unknown>) => {
    const notice = noticeFromEvent({ id: "1", name: "ticket_status_changed", data: { ticket_number: "INC-000001", ...data } });
    return render(<MemoryRouter>{notice && <NoticeCard notice={notice} />}</MemoryRouter>).container;
  };

  it("shows the note under the new status, as plain text", () => {
    const container = card({ from_status: "triaged", to_status: "cancelled", note: "<b>Trùng</b> **yêu cầu**" });
    expect(container).toHaveTextContent("Ticket INC-000001 chuyển sang trạng thái Đã hủy.");
    expect(container).toHaveTextContent("<b>Trùng</b> **yêu cầu**");
    expect(container.querySelector("b")).toBeNull();
  });

  it("says nothing about a status that did not move, only the news", () => {
    const container = card({ from_status: "cancelled", to_status: "cancelled", note: "Yêu cầu gốc đã được giải quyết." });
    expect(container).toHaveTextContent("Cập nhật về INC-000001Yêu cầu gốc đã được giải quyết.");
    expect(container).not.toHaveTextContent("chuyển sang");
    expect(container).not.toHaveTextContent("Đã hủy");
    expect(within(container).getByRole("link", { name: "INC-000001" })).toHaveAttribute("href", "/tickets/INC-000001");
  });
});

describe("history entries written for the requester", () => {
  const entry = (event_type: Parameters<typeof describeEvent>[0]["event_type"], payload: Record<string, unknown>) =>
    describeEvent({ event_type, actor_type: "system", payload });

  it("titles a notice about the duplicated request", () => {
    const linked = entry("linked", { public_note: "Yêu cầu gốc đã đóng." });
    expect(linked.sentence).toBe("Cập nhật về yêu cầu trùng.");
    expect(linked.notes.map((note) => note.text)).toEqual(["Yêu cầu gốc đã đóng."]);
    expect(entry("linked", {}).sentence).toBe("Liên kết với ticket khác.");
  });

  it.each([
    { approval_number: "APR-000045", public_note: "Đã chuyển cho người duyệt khác." },
    { approval_number: "APR-000045", previous_approver_id: 7, approver_id: 9 },
  ])("titles a change of approver without showing ids: %o", (payload) => {
    const changed = entry("approval_requested", payload);
    expect(changed.sentence).toBe("Đổi người duyệt yêu cầu APR-000045.");
    expect(JSON.stringify(changed)).not.toMatch(/[79]\b/);
  });

  it("keeps a first request as it was", () => {
    expect(entry("approval_requested", { approval_number: "APR-000045" }).sentence).toBe("Gửi yêu cầu phê duyệt APR-000045.");
  });
});
