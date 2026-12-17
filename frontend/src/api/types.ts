import type { components } from "./schema";

type Schemas = components["schemas"];

export type User = Schemas["UserOut"];
export type DemoAccount = Schemas["DemoAccountOut"];
export type Conversation = Schemas["ConversationOut"];
export type ConversationListItem = Schemas["ConversationListItem"];
export type Message = Schemas["MessageOut"];
export type Turn = Schemas["TurnOut"];
export type Handoff = Schemas["HandoffOut"];
export type TicketSummary = Schemas["TicketSummaryOut"];
export type TicketPage = Schemas["TicketPage"];
export type MyTicket = Schemas["MyTicketOut"];
export type TicketEvent = Schemas["TicketEventOut"];
export type ApprovalList = Schemas["ApprovalList"];
export type ApprovalSummary = Schemas["ApprovalSummaryOut"];
export type ApprovalDetail = Schemas["ApprovalDetailOut"];
export type Decision = Schemas["DecisionOut"];
export type DeskTicketPage = Schemas["DeskTicketPage"];
export type DeskTicketSummary = Schemas["DeskTicketSummaryOut"];
export type DeskTicket = Schemas["DeskTicketOut"];
export type TicketAction = Schemas["TicketActionOut"];
export type Phone = Schemas["PhoneOut"];
export type PhoneMessage = Schemas["PhoneMessageOut"];
export type Health = Schemas["Health"];
export type TicketStatus = Schemas["TicketStatus"];
export type Priority = Schemas["Priority"];
export type AssignedGroup = Schemas["AssignedGroup"];
