import { ApiError } from "@/api/client";
import type { Message } from "@/api/types";

export type ChatErrorAction = "retry" | "login_or_new" | "new_conversation" | "none";

export interface ChatErrorView {
  message: string;
  action: ChatErrorAction;
}

export const TURN_LIMIT_CODE = "turn_limit_reached";
export const CONVERSATION_CLOSED_CODE = "conversation_closed";

const NETWORK_MESSAGE = "Không gửi được tin nhắn vì mất kết nối mạng.";
const BUSY_MESSAGE =
  "Trợ lý vẫn đang xử lý tin nhắn trước của bạn. Hãy chờ câu trả lời hiện ra rồi gửi tiếp; nội dung bạn vừa gõ vẫn được giữ.";
const TURN_LIMIT_MESSAGE =
  "Hội thoại này đã đạt giới hạn số lượt cho khách chưa đăng nhập. Hãy đăng nhập hoặc mở hội thoại mới.";
const CLOSED_MESSAGE = "Hội thoại này đã kết thúc. Hãy mở hội thoại mới để tiếp tục.";
const RATE_LIMIT_FALLBACK = "Bạn đã vượt hạn mức gửi tin nhắn. Hãy thử lại sau.";

/** One message and one next step per kind of failure of a chat turn (UI_DESIGN 7.7). */
export function chatErrorView(error: unknown): ChatErrorView {
  if (!(error instanceof ApiError)) return { message: NETWORK_MESSAGE, action: "retry" };
  if (error.code === TURN_LIMIT_CODE) return { message: TURN_LIMIT_MESSAGE, action: "login_or_new" };
  if (error.code === CONVERSATION_CLOSED_CODE) return { message: CLOSED_MESSAGE, action: "new_conversation" };
  if (error.kind === "conversation_busy") return { message: BUSY_MESSAGE, action: "none" };
  if (error.kind === "rate_limited") return { message: error.message || RATE_LIMIT_FALLBACK, action: "none" };
  return { message: error.message, action: "none" };
}

export function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

/** The greatest `seq` of a history, which always holds the newest message even when only a part of it is loaded. */
export const newestSeq = (messages: readonly Message[]): number => messages.at(-1)?.seq ?? 0;

const storedAttempt = (messages: readonly Message[], seqBeforeAttempt: number) =>
  messages.find((m) => m.role === "user" && m.seq > seqBeforeAttempt);

/**
 * The server stored the message of an attempt when it holds a user message newer than the last one
 * known before sending. Seqs, not a count of messages: the history is loaded a page at a time.
 */
export function serverHasAttempt(messages: readonly Message[], seqBeforeAttempt: number): boolean {
  return storedAttempt(messages, seqBeforeAttempt) !== undefined;
}

export function attemptAnswered(messages: readonly Message[], seqBeforeAttempt: number): boolean {
  const stored = storedAttempt(messages, seqBeforeAttempt);
  return stored !== undefined && messages.some((m) => m.role === "assistant" && m.seq > stored.seq);
}
