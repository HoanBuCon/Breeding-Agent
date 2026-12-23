import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { approvalDetail, approvalPage, approvalSummary, ticketPage } from "./fixtures";
import { apiError, employee, type Handler, mockBackend, recordQueries, renderApp } from "./harness";

beforeEach(() => window.localStorage.clear());

describe("approval decision", () => {
  it("will not reject without a reason, and says why next to the field", async () => {
    const backend = mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => approvalDetail,
      "POST /api/approvals/APR-000045/decision": () => ({
        approval_number: "APR-000045",
        approval_status: "rejected",
        ticket_number: "INC-000123",
        ticket_status: "rejected",
      }),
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
    expect(backend.calls.find((call) => call.method === "POST")?.body).toEqual({
      approve: false,
      note: "Không đủ thẩm quyền",
    });
  });

  it("approves without a reason and puts reject on the left, approve on the right", async () => {
    const backend = mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => approvalDetail,
      "POST /api/approvals/APR-000045/decision": () => ({
        approval_number: "APR-000045",
        approval_status: "executed",
        ticket_number: "INC-000123",
        ticket_status: "resolved",
      }),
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
      "GET /api/approvals/APR-000045": () => ({
        ...approvalDetail,
        requester_verification: "session",
        details: { resource_code: "KT-CHUNGTU", resource_name: "Thư mục Chứng từ", odd_key: "x" },
      }),
    });
    renderApp("/approvals/APR-000045");
    await screen.findByRole("heading", { level: 1 });
    const page = screen.getByRole("main");
    for (const raw of ["session", "resource_code", "resource_name", "odd_key"]) expect(page).not.toHaveTextContent(raw);
    expect(page).toHaveTextContent("Mã tài nguyên");
    expect(page).toHaveTextContent("Thông tin thêm");
  });

  it("shows the verification in the list as a neutral badge", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals": () => approvalPage([approvalSummary], 1, 1),
    });
    renderApp("/approvals");
    const badge = await screen.findByText("Chưa xác minh");
    expect(badge).toHaveClass("bg-muted");
    expect(badge).not.toHaveClass("bg-warning-subtle");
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

describe("approvals: pending and processed", () => {
  const processed = [
    {
      ...approvalSummary,
      approval_number: "APR-000040",
      status: "rejected",
      action_type: "fulfil_catalog_item",
      ticket_subject: "Xin cấp chuột",
    },
    { ...approvalSummary, approval_number: "APR-000041", status: "execution_failed" },
  ];

  const backend = (handler: Handler) =>
    mockBackend({ "GET /api/auth/me": () => ({ ...employee, pending_approvals: 1 }), "GET /api/approvals": handler });

  it("asks for pending requests only on the first tab and labels every column in Vietnamese", async () => {
    const queries = recordQueries(() => approvalPage([approvalSummary], 1, 1));
    backend(queries.handler);
    renderApp("/approvals");
    const row = (await screen.findByRole("link", { name: "APR-000045" })).closest("tr")!;
    expect(queries.last().searchParams.getAll("status")).toEqual(["pending"]);
    expect(within(row).getByText("Cấp quyền truy cập")).toBeInTheDocument();
    expect(within(row).getByText("Xin quyền thư mục Kế toán")).toBeInTheDocument();
    expect(within(row).getByText("Chờ duyệt")).toBeInTheDocument();
    expect(row).not.toHaveTextContent(/grant_access|pending/);
    expect(screen.getByRole("tab", { name: "Chờ duyệt" })).toHaveAttribute("aria-selected", "true");
  });

  it("sends every status except pending on the processed tab, and goes back to page 1 when the tab changes", async () => {
    const queries = recordQueries((url) =>
      url.searchParams.getAll("status").includes("approved")
        ? approvalPage(processed, 60)
        : approvalPage([approvalSummary], 60, 1),
    );
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp("/approvals?page=3");
    await screen.findByText("51–60 trong tổng 60");
    await user.click(screen.getByRole("tab", { name: "Đã xử lý" }));
    await screen.findByRole("link", { name: "APR-000040" });
    expect(queries.last().searchParams.getAll("status").sort()).toEqual(
      ["approved", "execution_failed", "executed", "expired", "rejected"].sort(),
    );
    expect(queries.last().searchParams.get("offset")).toBe("0");
    expect(screen.getByText("Xin cấp chuột")).toBeInTheDocument();
    expect(screen.getByText("Cấp phát hạng mục từ danh mục")).toBeInTheDocument();
    expect(screen.getByText("Đã từ chối")).toBeInTheDocument();
    expect(screen.getByText("Đã duyệt, thực hiện lỗi")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Đã xử lý" })).toHaveAttribute("aria-selected", "true");
  });

  it("keeps the tab and page in the address and reads them back", async () => {
    const queries = recordQueries(() => approvalPage(processed, 60));
    backend(queries.handler);
    renderApp("/approvals?tab=done&page=2");
    await screen.findByText("26–50 trong tổng 60");
    expect(queries.last().searchParams.get("offset")).toBe("25");
    expect(queries.last().searchParams.getAll("status")).not.toContain("pending");
  });

  it("falls back to the pending tab for an unknown tab", async () => {
    const queries = recordQueries(() => approvalPage([], 0));
    backend(queries.handler);
    renderApp("/approvals?tab=whatever");
    await screen.findByText("Không có yêu cầu nào đang chờ bạn phê duyệt.");
    expect(queries.last().searchParams.getAll("status")).toEqual(["pending"]);
  });

  it("says each tab is empty in its own words", async () => {
    backend(() => approvalPage([], 0));
    const user = userEvent.setup();
    renderApp("/approvals");
    await screen.findByText("Không có yêu cầu nào đang chờ bạn phê duyệt.");
    await user.click(screen.getByRole("tab", { name: "Đã xử lý" }));
    expect(await screen.findByText("Bạn chưa xử lý yêu cầu nào.")).toBeInTheDocument();
  });

  it("moves between the tabs with the arrow keys", async () => {
    backend(() => approvalPage([], 0));
    const user = userEvent.setup();
    renderApp("/approvals");
    const pending = await screen.findByRole("tab", { name: "Chờ duyệt" });
    pending.focus();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Đã xử lý" })).toHaveFocus();
    expect(screen.getByRole("tab", { name: "Đã xử lý" })).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{ArrowLeft}");
    expect(screen.getByRole("tab", { name: "Chờ duyệt" })).toHaveAttribute("aria-selected", "true");
  });
});

describe("approval decision: what the server answers and who may decide", () => {
  const detailBackend = (decision: Handler, detail: unknown = approvalDetail) =>
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => detail,
      "POST /api/approvals/APR-000045/decision": decision,
    });

  it("shows a refusal of the reason next to the field and keeps what was typed", async () => {
    detailBackend(() => apiError(422, "invalid_rejection_reason", "Cần ghi lý do khi từ chối yêu cầu."));
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    const note = await screen.findByLabelText(/Ghi chú quyết định/);
    await user.type(note, "x");
    await user.click(screen.getByRole("button", { name: "Từ chối yêu cầu" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Từ chối yêu cầu" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Cần ghi lý do khi từ chối yêu cầu.");
    expect(note).toHaveAttribute("aria-invalid", "true");
    expect(note).toHaveAccessibleDescription(
      "Người yêu cầu sẽ đọc được lý do từ chối. Ghi chú khi phê duyệt không được gửi cho người yêu cầu. Cần ghi lý do khi từ chối yêu cầu.",
    );
    expect(note).toHaveValue("x");
    expect(screen.getAllByRole("alert")).toHaveLength(1);
  });

  it("drops the server's refusal as soon as the reason is edited", async () => {
    detailBackend(() => apiError(422, "invalid_rejection_reason", "Cần ghi lý do khi từ chối yêu cầu."));
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    const note = await screen.findByLabelText(/Ghi chú quyết định/);
    await user.type(note, "x");
    await user.click(screen.getByRole("button", { name: "Từ chối yêu cầu" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Từ chối yêu cầu" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await screen.findByRole("alert");
    await user.type(note, "y");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(note).toHaveValue("xy");
  });

  it("shows any other server error as an ordinary error, not as a problem with the reason", async () => {
    detailBackend(() => apiError(409, "approval_not_pending", "Yêu cầu đã được xử lý."));
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    await user.click(await screen.findByRole("button", { name: "Phê duyệt yêu cầu" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Yêu cầu đã được xử lý.");
    expect(screen.getByLabelText(/Ghi chú quyết định/)).not.toHaveAttribute("aria-invalid", "true");
  });

  it("offers the decision only while the request is pending", async () => {
    detailBackend(() => ({}), { ...approvalDetail, status: "pending" });
    const view = renderApp("/approvals/APR-000045");
    expect(await screen.findByRole("button", { name: "Phê duyệt yêu cầu" })).toBeInTheDocument();
    view.unmount();
    for (const status of ["approved", "executed", "rejected", "expired", "execution_failed"]) {
      detailBackend(() => ({}), { ...approvalDetail, status });
      const other = renderApp("/approvals/APR-000045");
      await screen.findByRole("heading", { level: 1 });
      expect(screen.queryByRole("button", { name: "Phê duyệt yêu cầu" })).toBeNull();
      expect(screen.queryByRole("button", { name: "Từ chối yêu cầu" })).toBeNull();
      expect(screen.queryByLabelText(/Ghi chú quyết định/)).toBeNull();
      other.unmount();
    }
  });
});

describe("the note of a decision", () => {
  it.each([
    ["withdrawn_by_requester", "Người yêu cầu đã rút yêu cầu"],
    ["Không đủ thẩm quyền", "Không đủ thẩm quyền"],
    ["WITHDRAWN_BY_REQUESTER", "WITHDRAWN_BY_REQUESTER"],
  ])("shows %j as %j", async (note, shown) => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => ({ ...approvalDetail, status: "expired", decision_note: note }),
    });
    renderApp("/approvals/APR-000045");
    const main = await screen.findByRole("main");
    await screen.findByText("Ghi chú quyết định:");
    expect(main).toHaveTextContent(`Ghi chú quyết định: ${shown}`);
    if (note === "withdrawn_by_requester") expect(main).not.toHaveTextContent("withdrawn_by_requester");
  });
});
