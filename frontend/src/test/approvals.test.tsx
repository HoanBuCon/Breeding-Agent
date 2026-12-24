import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { approvalDetail, approvalPage, approvalSummary } from "./fixtures";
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
});

describe("approval decision: what the server answers and who may decide", () => {
  const detailBackend = (decision: Handler, detail: unknown = approvalDetail) =>
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => detail,
      "POST /api/approvals/APR-000045/decision": decision,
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
