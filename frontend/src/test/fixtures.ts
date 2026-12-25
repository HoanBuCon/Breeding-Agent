const WHEN = "2026-12-16T08:00:00Z";

export const deskSummary = (overrides: Record<string, unknown> = {}) => ({
  number: "INC-000123",
  type: "incident",
  subject: "Không vào được VPN từ nhà",
  category: "network",
  subcategory: "vpn",
  priority: "P2",
  status: "in_progress",
  assigned_group: "L1",
  escalated: false,
  sla_breached: false,
  sla_resolve_due: "2026-12-17T08:00:00Z",
  created_at: WHEN,
  updated_at: WHEN,
  requester_code: "NV0001",
  requester_name: "Nhân viên thường",
  assignee_code: "NV0100",
  assignee_name: "Nhân viên IT",
  ...overrides,
});

export const deskTicket = (overrides: Record<string, unknown> = {}) => ({
  ...deskSummary(),
  description: "Đã thử khởi động lại máy nhưng vẫn báo lỗi xác thực.",
  agent_summary: "Người dùng báo mất kết nối VPN từ sáng nay",
  requester_messages: ["VPN của em không vào được từ sáng"],
  agent_summary_label: "AI tóm tắt — chưa kiểm chứng",
  requester_verification: "session",
  impact: "medium",
  urgency: "high",
  priority_confirmed: true,
  channel: "chat",
  sla_response_due: "2026-12-16T10:00:00Z",
  sla_paused_since: null,
  reopen_count: 0,
  next_statuses: ["pending_user", "resolved", "closed", "cancelled"],
  parent_number: null,
  duplicate_numbers: [],
  events: [{ event_type: "created", actor_type: "agent", payload: {}, created_at: WHEN }],
  ...overrides,
});

export const myTicket = (overrides: Record<string, unknown> = {}) => {
  return {
    ...deskSummary({
      requester_code: undefined,
      requester_name: undefined,
      assignee_code: undefined,
      assignee_name: undefined,
    }),
    duplicate_of: null,
    reopen_until: null,
    can_cancel: false,
    description: "Đã thử khởi động lại máy nhưng vẫn báo lỗi xác thực.",
    requester_verification: "session",
    agent_summary: null,
    agent_summary_label: "AI tóm tắt — chưa kiểm chứng",
    events: [{ event_type: "created", actor_type: "agent", payload: {}, created_at: WHEN }],
    ...overrides,
  };
};

export const messagePage = (items: readonly unknown[], hasMore = false) => ({ items, has_more: hasMore });

export const ticketPage = (items: readonly unknown[], total = items.length) => ({ items, total });

export const approvalPage = (items: readonly unknown[], total = items.length, pendingCount = 0) => ({
  items,
  total,
  pending_count: pendingCount,
});

export const approvalSummary = {
  approval_number: "APR-000045",
  ticket_number: "INC-000123",
  requester_code: "NV0002",
  requester_name: "Người xin",
  requester_verification: "none",
  justification: "Cần quyền truy cập thư mục Kế toán để đối soát cuối tháng",
  created_at: WHEN,
  expires_at: "2026-12-23T08:00:00Z",
  action_type: "grant_access",
  status: "pending",
  ticket_subject: "Xin quyền thư mục Kế toán",
  details: {},
};

export const approvalDetail = {
  ...approvalSummary,
  decision_note: null,
  decided_at: null,
  ticket_description: "Cần đối soát cuối tháng",
  ticket_summary: "Người dùng tự khai là nhân viên kế toán",
  requester_messages: ["Em cần xem thư mục Kế toán để đối soát"],
  ticket_summary_label: "AI tóm tắt — chưa kiểm chứng",
};

export const conversationItem = {
  public_id: "c1",
  status: "active",
  started_at: WHEN,
  preview: "Quy định mật khẩu?",
  title: null,
  pinned: false,
};

export const auditEntry = (overrides: Record<string, unknown> = {}) => ({
  id: 41,
  ts: "2026-12-16T08:00:00Z",
  actor_type: "employee",
  actor_code: "NV0100",
  actor_name: "Nhân viên IT",
  channel: "portal",
  action: "ticket.assign",
  target_type: "ticket",
  target_ref: "INC-000123",
  outcome: "success",
  rule_ids: [],
  policy_mode: "enforce",
  ticket_number: "INC-000123",
  conversation_public_id: null,
  details: { assignee_code: "NV0101" },
  ...overrides,
});

export const auditPage = (items: readonly unknown[], total = items.length) => ({ items, total });

/** What opening a conversation answers: signed out, nothing waiting. */
export const conversation = (overrides: Record<string, unknown> = {}) => ({
  public_id: "c1",
  status: "active",
  identity_level: "unverified",
  started_at: "2026-12-16T08:00:00Z",
  awaiting_otp: false,
  last_event_id: 0,
  first_unreported_event_id: null,
  ...overrides,
});
