import type { components } from "./schema";

type Schemas = components["schemas"];

export type User = Schemas["UserOut"];
export type DemoAccount = Schemas["DemoAccountOut"];
export type DemoCompany = Schemas["DemoCompanyOut"];
export type DemoPerson = Schemas["DemoPersonOut"];
export type DemoResource = Schemas["DemoResourceOut"];
export type DemoScenario = Schemas["DemoScenarioOut"];
export type DemoDocument = Schemas["DemoDocumentOut"];
export type UserRole = Schemas["EmployeeRole"];
export type DemoPhone = Schemas["DemoPhoneOut"];
export type Conversation = Schemas["ConversationOut"];
export type ConversationListItem = Schemas["ConversationListItem"];
export type Message = Schemas["MessageOut"];
export type MessagePage = Schemas["MessagePage"];
export type StaffMember = Schemas["StaffMemberOut"];
export type Turn = Schemas["TurnOut"];
export type Handoff = Schemas["HandoffOut"];
export type TicketSummary = Schemas["TicketSummaryOut"];
export type TicketPage = Schemas["TicketPage"];
export type MyTicket = Schemas["MyTicketOut"];
export type TicketEvent = Schemas["TicketEventOut"];
export type ApprovalStatus = Schemas["ApprovalStatus"];
export type ApprovalActionType = Schemas["ApprovalActionType"];
export type Citation = Schemas["CitationOut"];
export type ApprovalList = Schemas["ApprovalList"];
export type DepartmentRequestList = Schemas["DepartmentRequestList"];
export type ApprovalDetail = Schemas["ApprovalDetailOut"];
export type Decision = Schemas["DecisionOut"];
export type DeskTicketPage = Schemas["DeskTicketPage"];
export type DeskTicketSummary = Schemas["DeskTicketSummaryOut"];
export type DeskTicket = Schemas["DeskTicketOut"];
export type TicketAction = Schemas["TicketActionOut"];
export type AuditEntry = Schemas["AuditEntryOut"];
export type AuditPage = Schemas["AuditPage"];
export type LockedAccount = Schemas["LockedAccountOut"];
export type LockedAccountPage = Schemas["LockedAccountPage"];
export type SyncOverview = Schemas["SyncOverviewOut"];
export type SyncState = Schemas["SyncState"];
export type SyncTicket = Schemas["SyncTicketOut"];
export type SyncTicketPage = Schemas["SyncTicketPage"];
export type SyncRetried = Schemas["SyncRetryOut"];
export type SyncConflict = Schemas["SyncConflictOut"];
export type SyncConflictKind = Schemas["SyncConflictKind"];
export type SyncConflictPage = Schemas["SyncConflictPage"];
export type UnlockedAccount = Schemas["UnlockedOut"];
export type AuditOutcome = Schemas["AuditOutcome"];
export type TraceList = Schemas["TraceList"];
export type TraceListItem = Schemas["TraceListItem"];
export type TraceIdentity = Schemas["TraceIdentity"];
export type TraceDetail = Schemas["TraceDetail"];
export type TraceTurn = Schemas["TraceTurn"];
export type TraceItem = TraceTurn["items"][number];
export type TraceMessageItem = Schemas["TraceMessageItem"];
export type TraceToolItem = Schemas["TraceToolItem"];
export type TraceLlmItem = Schemas["TraceLlmItem"];
export type TraceEventItem = Schemas["TraceEventItem"];
export type Phone = Schemas["PhoneOut"];
export type Health = Schemas["Health"];
export type ReopenedTicket = Schemas["ReopenedTicketOut"];
export type DeskSortKey = Schemas["DeskTicketSort"];
export type MySortKey = Schemas["MyTicketSort"];
export type SortOrderName = Schemas["SortOrder"];
export type TicketStatus = Schemas["TicketStatus"];
export type Priority = Schemas["Priority"];
export type AssignedGroup = Schemas["AssignedGroup"];
export type Person = Schemas["PersonOut"];
export type SearchResults = Schemas["SearchOut"];
export type PeoplePage = Schemas["PeoplePage"];
export type PersonActionName = Person["actions"][number];
export type EmploymentStatus = Schemas["EmploymentStatus"];
export type Department = Schemas["DepartmentOut"];
export type Onboarded = Schemas["OnboardedOut"];
export type Transferred = Schemas["TransferredOut"];
export type Offboarded = Schemas["OffboardedOut"];
export type MyAccess = Schemas["MyAccessOut"];
export type OwnedResource = Schemas["OwnedResourceOut"];
export type AccessHolderList = Schemas["AccessHolderList"];
export type DeviceVerification = Schemas["DeviceVerification"];
export type AccessRevoked = Schemas["AccessRevokedOut"];

/** What the lists accept in their query string. */
export type MyTicketsFilter = {
  status?: TicketStatus;
  sort?: MySortKey;
  order?: SortOrderName;
  limit?: number;
  offset?: number;
};

/** Of a list with nothing to filter by. */
export type PageFilter = {
  limit?: number;
  offset?: number;
};

export type ApprovalsFilter = {
  status?: readonly ApprovalStatus[];
  limit?: number;
  offset?: number;
};

export type AccessHoldersFilter = {
  resource?: string;
  limit?: number;
  offset?: number;
};

export type DeskFilter = {
  q?: string;
  mine?: boolean;
  status?: readonly TicketStatus[];
  priority?: Priority;
  group?: AssignedGroup;
  sort?: DeskSortKey;
  order?: SortOrderName;
  limit?: number;
  offset?: number;
};

export type LockedAccountsFilter = {
  q?: string;
  limit?: number;
  offset?: number;
};

export type SyncTicketsFilter = {
  state?: SyncState;
  limit?: number;
  offset?: number;
};

export type PeopleFilter = {
  q?: string;
  limit?: number;
  offset?: number;
};

export type TraceFilter = {
  ticket?: string;
  employee?: string;
  conversation?: string;
  blocked?: boolean;
  limit?: number;
  offset?: number;
};

export type AuditFilter = {
  from?: string;
  to?: string;
  actor_type?: "agent" | "employee" | "system";
  actor?: string;
  channel?: "agent" | "portal" | "system";
  action?: string;
  outcome?: AuditOutcome;
  rule_id?: string;
  ticket?: string;
  conversation?: string;
  order?: SortOrderName;
  limit?: number;
  offset?: number;
};
