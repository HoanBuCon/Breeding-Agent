import type {
  AccessHoldersFilter,
  ApprovalsFilter,
  PageFilter,
  AuditFilter,
  DeskFilter,
  MyTicketsFilter,
  PeopleFilter,
  LockedAccountsFilter,
  SyncTicketsFilter,
  TraceFilter,
} from "./types";

type Page = { limit: number; offset: number };

/**
 * Every key of the query cache. A shorter key is a prefix of the longer ones, so refreshing `tickets`
 * refreshes the list and each ticket. A list key ends with its filter (`keepRowsOfSameList` reads it).
 */
export const queryKeys = {
  me: ["me"] as const,
  demoAccounts: ["demo-accounts"] as const,
  demoCompany: ["demo", "company"] as const,
  demoDocuments: ["demo", "documents"] as const,
  health: ["health"] as const,
  phone: (token: string) => ["phone", token] as const,

  conversations: ["conversations"] as const,
  conversation: (id: string) => ["conversation", id] as const,
  /** A new code can go to another phone, so it is read again when one is asked for. */
  demoPhone: (id: string, awaitingOtp: boolean) => ["conversation", id, "demo-phone", awaitingOtp] as const,
  messages: (id: string) => ["conversation", id, "messages"] as const,

  tickets: ["tickets"] as const,
  myTickets: (filter: MyTicketsFilter) => ["tickets", "mine", filter] as const,
  myTicketsOnHome: ["tickets", "mine", "home"] as const,
  myTicket: (number: string) => ["tickets", "mine", number] as const,

  approvals: ["approvals"] as const,
  approvalList: (filter: ApprovalsFilter) => ["approvals", "list", filter] as const,
  departmentRequests: (filter: PageFilter) => ["approvals", "department", filter] as const,
  ownedResources: ["approvals", "owned-resources"] as const,
  accessHolders: (filter: AccessHoldersFilter) => ["approvals", "holders", filter] as const,
  approval: (number: string) => ["approvals", number] as const,

  desk: ["desk"] as const,
  deskQueue: (filter: DeskFilter) => ["desk", "queue", filter] as const,
  deskQueueOnHome: ["desk", "queue", "home"] as const,
  deskTicket: (number: string) => ["desk", "ticket", number] as const,
  /** Outside `desk`: handling a ticket does not change who works in IT. */
  deskStaff: ["desk-staff"] as const,

  lockedAccounts: ["locked-accounts"] as const,
  lockedAccountList: (filter: LockedAccountsFilter) => ["locked-accounts", filter] as const,

  sync: ["sync"] as const,
  syncConflicts: (filter: PageFilter) => ["sync", "conflicts", filter] as const,
  syncOverview: ["sync", "overview"] as const,
  syncTickets: (filter: SyncTicketsFilter) => ["sync", "tickets", filter] as const,

  people: ["people"] as const,
  peopleList: (filter: PeopleFilter) => ["people", "list", filter] as const,
  departments: ["people", "departments"] as const,
  search: (q: string) => ["search", q] as const,
  myAccess: ["my-access"] as const,

  auditLog: (filter: AuditFilter) => ["audit", filter] as const,
  traceList: (filter: TraceFilter) => ["trace", filter] as const,
  traceDetail: (request: Page & { publicId: string }) => ["trace-detail", request] as const,
};
