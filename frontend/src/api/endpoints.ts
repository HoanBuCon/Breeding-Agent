import { buildUrl, request } from "./client";
import type {
  AccessHolderList,
  AccessHoldersFilter,
  AccessRevoked,
  ApprovalDetail,
  ApprovalList,
  ApprovalsFilter,
  DepartmentRequestList,
  PageFilter,
  AssignedGroup,
  AuditFilter,
  AuditPage,
  Conversation,
  ConversationListItem,
  Decision,
  DemoAccount,
  DemoCompany,
  DemoDocument,
  DemoPhone,
  Department,
  DeskFilter,
  DeviceVerification,
  DeskTicket,
  DeskTicketPage,
  Handoff,
  Health,
  MessagePage,
  MyAccess,
  MyTicket,
  MyTicketsFilter,
  OwnedResource,
  Offboarded,
  Onboarded,
  PeopleFilter,
  PeoplePage,
  SearchResults,
  Phone,
  Priority,
  UnlockedAccount,
  ReopenedTicket,
  LockedAccountPage,
  LockedAccountsFilter,
  StaffMember,
  SyncConflictPage,
  SyncOverview,
  SyncRetried,
  SyncTicketPage,
  SyncTicketsFilter,
  TicketAction,
  TicketPage,
  TicketStatus,
  TraceDetail,
  TraceFilter,
  TraceList,
  Transferred,
  Turn,
  User,
} from "./types";

const enc = encodeURIComponent;

export const api = {
  health: () => request<Health>("GET", "/health"),

  me: () => request<User>("GET", "/auth/me", { expectUnauthorized: true }),
  login: (username: string, password: string) =>
    request<User>("POST", "/auth/login", {
      body: { username, password },
      expectUnauthorized: true,
    }),
  logout: () => request<void>("POST", "/auth/logout"),
  changePassword: (current_password: string, new_password: string) =>
    request<User>("POST", "/auth/change-password", { body: { current_password, new_password } }),
  demoAccounts: () => request<DemoAccount[]>("GET", "/auth/demo-accounts"),
  demoLogin: (employee_code: string) => request<User>("POST", "/auth/demo-login", { body: { employee_code } }),
  demoCompany: () => request<DemoCompany>("GET", "/demo/company"),
  demoDocuments: () => request<DemoDocument[]>("GET", "/demo/documents"),
  resetDemo: () => request<void>("POST", "/auth/demo-reset"),

  openConversation: () => request<Conversation>("POST", "/conversations"),
  listConversations: () => request<ConversationListItem[]>("GET", "/conversations"),
  getConversation: (id: string) => request<Conversation>("GET", `/conversations/${enc(id)}`),
  /** The newest page of the history, or the page just before `beforeSeq`. */
  listMessages: (id: string, beforeSeq?: number) =>
    request<MessagePage>("GET", `/conversations/${enc(id)}/messages`, { query: { before_seq: beforeSeq } }),
  sendMessage: (id: string, text: string, signal?: AbortSignal) =>
    request<Turn>("POST", `/conversations/${enc(id)}/messages`, { body: { text }, signal }),
  // The code goes only here, never through sendMessage (FR-CHAT-02).
  submitOtp: (id: string, code: string) => request<Turn>("POST", `/conversations/${enc(id)}/otp`, { body: { code } }),
  demoPhone: (id: string) => request<DemoPhone>("GET", `/conversations/${enc(id)}/demo-phone`),
  renameConversation: (id: string, title: string) =>
    request<void>("POST", `/conversations/${enc(id)}/title`, { body: { title } }),
  pinConversation: (id: string, pinned: boolean) =>
    request<void>("POST", `/conversations/${enc(id)}/pin`, { body: { pinned } }),
  handoff: (id: string) => request<Handoff>("POST", `/conversations/${enc(id)}/handoff`),

  myTickets: (filter: MyTicketsFilter) => request<TicketPage>("GET", "/tickets", { query: filter }),
  myTicket: (number: string) => request<MyTicket>("GET", `/tickets/${enc(number)}`),
  reopenMyTicket: (number: string, reason: string) =>
    request<ReopenedTicket>("POST", `/tickets/${enc(number)}/reopen`, { body: { reason } }),

  cancelMyTicket: (number: string) => request<TicketAction>("POST", `/tickets/${enc(number)}/cancel`),

  approvals: (filter: ApprovalsFilter) => request<ApprovalList>("GET", "/approvals", { query: filter }),
  departmentRequests: (filter: PageFilter) =>
    request<DepartmentRequestList>("GET", "/approvals/department", { query: filter }),
  approval: (number: string) => request<ApprovalDetail>("GET", `/approvals/${enc(number)}`),
  decide: (number: string, approve: boolean, note?: string) =>
    request<Decision>("POST", `/approvals/${enc(number)}/decision`, { body: { approve, note } }),

  replyMyTicket: (number: string, text: string) =>
    request<TicketAction>("POST", `/tickets/${enc(number)}/reply`, { body: { text } }),

  deskQueue: (filter: DeskFilter) => request<DeskTicketPage>("GET", "/desk/tickets", { query: filter }),
  deskTicket: (number: string) => request<DeskTicket>("GET", `/desk/tickets/${enc(number)}`),
  deskClaim: (number: string) => request<TicketAction>("POST", `/desk/tickets/${enc(number)}/claim`),
  deskTriage: (number: string, priority?: Priority, note?: string) =>
    request<TicketAction>("POST", `/desk/tickets/${enc(number)}/triage`, {
      body: { priority, note },
    }),
  deskChangeStatus: (number: string, status: TicketStatus, note?: string) =>
    request<TicketAction>("POST", `/desk/tickets/${enc(number)}/status`, {
      body: { status, note },
    }),
  deskStaff: () => request<StaffMember[]>("GET", "/desk/staff"),
  deskAssign: (number: string, employeeCode: string) =>
    request<TicketAction>("POST", `/desk/tickets/${enc(number)}/assign`, { body: { employee_code: employeeCode } }),
  deskChangeGroup: (number: string, group: AssignedGroup, reason: string) =>
    request<TicketAction>("POST", `/desk/tickets/${enc(number)}/group`, { body: { group, reason } }),
  deskLinkDuplicate: (number: string, parentNumber: string) =>
    request<TicketAction>("POST", `/desk/tickets/${enc(number)}/duplicate`, { body: { parent_number: parentNumber } }),
  deskAddNote: (number: string, text: string) =>
    request<TicketAction>("POST", `/desk/tickets/${enc(number)}/notes`, { body: { text } }),

  changeDevice: (number: string, phoneNumber: string, method: DeviceVerification, note: string) =>
    request<TicketAction>("POST", `/desk/tickets/${enc(number)}/device`, {
      body: { phone_number: phoneNumber, verification_method: method, verification_note: note },
    }),

  lockedAccounts: (filter: LockedAccountsFilter) =>
    request<LockedAccountPage>("GET", "/desk/locked-accounts", { query: filter }),
  unlockAccount: (employeeCode: string, note: string, resetPassword: boolean) =>
    request<UnlockedAccount>("POST", `/desk/locked-accounts/${enc(employeeCode)}/unlock`, {
      body: { verification_note: note, reset_password: resetPassword },
    }),

  syncOverview: () => request<SyncOverview>("GET", "/desk/sync"),
  syncTickets: (filter: SyncTicketsFilter) => request<SyncTicketPage>("GET", "/desk/sync/tickets", { query: filter }),
  syncConflicts: (filter: PageFilter) => request<SyncConflictPage>("GET", "/desk/sync/conflicts", { query: filter }),
  retrySync: (number: string) => request<SyncRetried>("POST", `/desk/sync/tickets/${enc(number)}/retry`),
  retryFailedSync: () => request<SyncRetried>("POST", "/desk/sync/retry"),

  people: (filter: PeopleFilter) => request<PeoplePage>("GET", "/people", { query: filter }),
  peopleDepartments: () => request<Department[]>("GET", "/people/departments"),
  onboard: (employeeCode: string, phoneNumber?: string) =>
    request<Onboarded>("POST", `/people/${enc(employeeCode)}/onboard`, {
      body: phoneNumber ? { phone_number: phoneNumber } : undefined,
    }),
  transfer: (employeeCode: string, departmentCode: string) =>
    request<Transferred>("POST", `/people/${enc(employeeCode)}/transfer`, {
      body: { department_code: departmentCode },
    }),
  offboard: (employeeCode: string) => request<Offboarded>("POST", `/people/${enc(employeeCode)}/offboard`),
  myAccess: () => request<MyAccess[]>("GET", "/access/mine"),
  ownedResources: () => request<OwnedResource[]>("GET", "/access/owned"),
  accessHolders: (filter: AccessHoldersFilter) =>
    request<AccessHolderList>("GET", "/access/holders", { query: filter }),
  revokeAccess: (resourceCode: string) => request<AccessRevoked>("POST", `/access/${enc(resourceCode)}/revoke`),

  search: (q: string) => request<SearchResults>("GET", "/search", { query: { q } }),

  auditList: (filter: AuditFilter) => request<AuditPage>("GET", "/desk/audit", { query: filter }),

  traceList: (filter: TraceFilter) => request<TraceList>("GET", "/desk/trace", { query: filter }),

  traceGet: (publicId: string, page: { limit: number; offset: number }) =>
    request<TraceDetail>("GET", `/desk/trace/${enc(publicId)}`, { query: page }),

  phone: (token: string, afterId?: number) =>
    request<Phone>("GET", `/phone/${enc(token)}`, { query: { after_id: afterId } }),
};

/** Where the browser downloads the CSV of a filtered log; the server ignores paging and applies its own row cap. */
export function auditExportUrl(filter: Omit<AuditFilter, "limit" | "offset">): string {
  return buildUrl("/desk/audit/export.csv", filter);
}
