import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiError, mockBackend, recordQueries, renderApp, router, staff, type Handler } from "./harness";

beforeEach(() => window.localStorage.clear());
afterEach(() => vi.useRealTimers());

const admin = { ...staff, employee_code: "NV0200", full_name: "Quản trị IT", role: "it_admin" };

const ago = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString();

const overview = (overrides: Record<string, unknown> = {}) => ({
  ticket_desk: "glpi",
  enabled: true,
  last_run_started_at: ago(1),
  last_run_finished_at: ago(1),
  last_error: null,
  pending: 3,
  synced: 20,
  failed: 2,
  conflict: 1,
  ...overrides,
});

const row = (number: string, overrides: Record<string, unknown> = {}) => ({
  ticket_number: number,
  subject: `Tiêu đề ${number}`,
  state: "failed",
  external_id: null,
  attempts: 1,
  next_attempt_at: null,
  last_error: "Hệ thống ngoài từ chối trường loại.",
  synced_at: null,
  requester_attached: false,
  ...overrides,
});

const RETRY_ONE = "POST /api/desk/sync/tickets/INC-000001/retry";
const RETRY_ALL = "POST /api/desk/sync/retry";

function backend(handlers: Record<string, Handler> = {}, summary: Record<string, unknown> = {}) {
  const list = recordQueries(() => ({ items: [row("INC-000001")], total: 1 }));
  const mock = mockBackend({
    "GET /api/auth/me": () => admin,
    "GET /api/desk/sync": () => overview(summary),
    "GET /api/desk/sync/tickets": list.handler,
    ...handlers,
  });
  return { ...mock, list };
}

const tab = (name: RegExp) => screen.findByRole("tab", { name });
const posts = (calls: { method: string; path: string }[]) => calls.filter((call) => call.method === "POST");

describe("the sync page", () => {
  it("is closed to an IT agent and not offered in the menu", async () => {
    const { calls } = mockBackend({ "GET /api/auth/me": () => staff });
    renderApp("/desk/sync");
    expect(await screen.findByText("Khu vực này chỉ dành cho quản trị IT.")).toBeInTheDocument();
    expect(calls.some((call) => call.path.startsWith("/api/desk/sync"))).toBe(false);
    expect(screen.queryByRole("link", { name: "Đồng bộ" })).toBeNull();
  });

  it("is in the menu of the IT admin, as the current page and nothing else", async () => {
    backend();
    renderApp("/desk/sync");
    await tab(/^Lỗi/);
    expect(screen.getByRole("link", { name: "Đồng bộ" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Hàng đợi" })).not.toHaveAttribute("aria-current");
  });

  it("says only that the sync is off, and asks for no tickets", async () => {
    const { calls } = backend({}, { enabled: false, ticket_desk: "core", failed: 0 });
    renderApp("/desk/sync");
    expect(await screen.findByText("Chưa bật đồng bộ.")).toBeInTheDocument();
    expect(screen.getByText("Ticket đang được xử lý trên hệ thống này.")).toBeInTheDocument();
    expect(screen.queryByRole("tablist")).toBeNull();
    expect(screen.queryByRole("button", { name: /Thử lại/ })).toBeNull();
    expect(calls.some((call) => call.path === "/api/desk/sync/tickets")).toBe(false);
  });

  it("shows why the overview did not load and loads it again on request", async () => {
    let fail = true;
    backend({
      "GET /api/desk/sync": () => (fail ? apiError(500, "internal", "Máy chủ gặp lỗi.") : overview()),
    });
    const user = userEvent.setup();
    renderApp("/desk/sync");
    expect(await screen.findByText("Không tải được dữ liệu")).toBeInTheDocument();
    fail = false;
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await tab(/^Tất cả \(26\)/)).toBeInTheDocument();
  });

  it("opens on the failed tickets and links each to the IT ticket page", async () => {
    const { list } = backend();
    renderApp("/desk/sync");
    expect(await tab(/^Lỗi \(2\)/)).toHaveAttribute("aria-selected", "true");
    const link = await screen.findByRole("link", { name: "INC-000001" });
    expect(link).toHaveAttribute("href", "/desk/INC-000001");
    expect(list.last().searchParams.get("state")).toBe("failed");
    for (const name of [/^Đang chờ \(3\)/, /^Xung đột \(1\)/, /^Đã đồng bộ \(20\)/])
      expect(screen.getByRole("tab", { name })).toBeInTheDocument();
  });

  it.each([
    [{ failed: 0 }, "conflict"],
    [{ failed: 0, conflict: 0 }, null],
  ])("opens on what needs attention when the counts are %o", async (counts, state) => {
    const { list } = backend({}, counts);
    renderApp("/desk/sync");
    await screen.findByRole("link", { name: "INC-000001" });
    expect(list.last().searchParams.get("state")).toBe(state);
  });

  it("keeps the chosen filter in the address and returns to the first page", async () => {
    const { list } = backend();
    const user = userEvent.setup();
    renderApp("/desk/sync?state=synced&page=2");
    expect(await tab(/^Đã đồng bộ/)).toHaveAttribute("aria-selected", "true");
    await waitFor(() => expect(list.last().searchParams.get("offset")).toBe("25"));

    await user.click(screen.getByRole("tab", { name: /^Tất cả/ }));

    await waitFor(() => expect(router.location.search).toBe("?state=all"));
    expect(list.last().searchParams.get("state")).toBeNull();
    expect(list.last().searchParams.get("offset")).toBe("0");
    expect(screen.getByRole("tab", { name: /^Tất cả/ })).toHaveAttribute("aria-selected", "true");
  });

  it("offers a retry only where the server would take it", async () => {
    backend({
      "GET /api/desk/sync/tickets": () => ({
        items: [
          row("INC-000001"),
          row("INC-000002", { state: "conflict" }),
          row("INC-000003", { state: "pending", attempts: 2 }),
          row("INC-000004", { state: "pending", attempts: 0, last_error: null }),
          row("INC-000005", { state: "synced", attempts: 0, last_error: null }),
        ],
        total: 5,
      }),
    });
    renderApp("/desk/sync?state=all");
    await screen.findByRole("link", { name: "INC-000005" });
    const offered = screen.getAllByRole("button", { name: /^Thử lại ticket/ }).map((b) => b.getAttribute("aria-label"));
    expect(offered).toEqual(["Thử lại ticket INC-000001", "Thử lại ticket INC-000002", "Thử lại ticket INC-000003"]);
  });

  it("retries one ticket, says so and reloads the counts", async () => {
    let failed = 2;
    const { calls } = backend({
      "GET /api/desk/sync": () => overview({ failed }),
      [RETRY_ONE]: () => {
        failed = 1;
        return { retried: 1 };
      },
    });
    const user = userEvent.setup();
    renderApp("/desk/sync");
    await user.click(await screen.findByRole("button", { name: "Thử lại ticket INC-000001" }));

    expect(await tab(/^Lỗi \(1\)/)).toBeInTheDocument();
    expect(posts(calls)).toHaveLength(1);
    expect(screen.getByRole("region", { name: "Thông báo" })).toHaveTextContent("Đã xếp ticket INC-000001");
  });

  it("says which ticket could not be retried and why", async () => {
    backend({ [RETRY_ONE]: () => apiError(409, "nothing_to_retry", "Ticket này không có việc cần thử lại.") });
    const user = userEvent.setup();
    renderApp("/desk/sync");
    await user.click(await screen.findByRole("button", { name: "Thử lại ticket INC-000001" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Không thử lại được ticket INC-000001. Ticket này không có việc cần thử lại.",
    );
  });

  it("retries every failed ticket only after the number is confirmed", async () => {
    let failed = 2;
    const { calls } = backend({
      "GET /api/desk/sync": () => overview({ failed }),
      [RETRY_ALL]: () => {
        failed = 0;
        return { retried: 2 };
      },
    });
    const user = userEvent.setup();
    renderApp("/desk/sync");
    await user.click(await screen.findByRole("button", { name: "Thử lại tất cả ticket lỗi" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("2 ticket lỗi");
    expect(posts(calls)).toHaveLength(0);

    await user.click(within(dialog).getByRole("button", { name: "Thử lại 2 ticket" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts(calls)).toHaveLength(1);
    expect(screen.getByRole("region", { name: "Thông báo" })).toHaveTextContent("Đã xếp 2 ticket lỗi");
    await waitFor(() => expect(screen.queryByRole("button", { name: "Thử lại tất cả ticket lỗi" })).toBeNull());
  });

  it("keeps the dialog open and says why when retrying all is refused", async () => {
    backend({ [RETRY_ALL]: () => apiError(409, "sync_disabled", "Chưa bật đồng bộ.") });
    const user = userEvent.setup();
    renderApp("/desk/sync");
    await user.click(await screen.findByRole("button", { name: "Thử lại tất cả ticket lỗi" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Thử lại 2 ticket" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Chưa bật đồng bộ.");
  });

  it("does not offer to retry all when nothing failed", async () => {
    backend({}, { failed: 0 });
    renderApp("/desk/sync");
    await screen.findByRole("link", { name: "INC-000001" });
    expect(screen.queryByRole("button", { name: "Thử lại tất cả ticket lỗi" })).toBeNull();
  });

  it.each([
    [{}, /Lần chạy cuối .*, đã xong\./, false],
    [{ last_run_started_at: ago(9), last_run_finished_at: ago(8) }, /Lần chạy cuối .*, đã xong\./, true],
    [{ last_run_started_at: ago(1), last_run_finished_at: null }, /Đang chạy, bắt đầu lúc/, false],
    [{ last_run_started_at: ago(9), last_run_finished_at: null }, /Đang chạy, bắt đầu lúc/, true],
    [{ last_run_started_at: null, last_run_finished_at: null }, /chưa chạy lần nào/, false],
  ])("sums up the last run %#", async (run, text, stale) => {
    backend({}, run);
    renderApp("/desk/sync");
    expect(await screen.findByText(text)).toBeInTheDocument();
    expect(screen.queryByText(/có thể đã dừng/) !== null).toBe(stale);
  });

  it("names the error that stopped the run", async () => {
    backend({}, { last_error: "Không kết nối được hệ thống ngoài." });
    renderApp("/desk/sync");
    expect(await screen.findByText(/dừng vì lỗi/)).toBeInTheDocument();
    expect(screen.getByText(/Lỗi: Không kết nối được hệ thống ngoài\./)).toBeInTheDocument();
  });

  it("refreshes by itself without leaving the list being read, even when nothing fails any more", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let failed = 2;
    const { list } = backend({ "GET /api/desk/sync": () => overview({ failed }) });
    renderApp("/desk/sync");
    await screen.findByRole("link", { name: "INC-000001" });
    const asked = list.seen.length;
    failed = 0;

    await act(() => vi.advanceTimersByTimeAsync(31_000));

    expect(await tab(/^Lỗi \(0\)/)).toHaveAttribute("aria-selected", "true");
    expect(list.seen.length).toBeGreaterThan(asked);
    expect(list.last().searchParams.get("state")).toBe("failed");
  });
});
