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

const userMessageCount = (messages: readonly Message[]) => messages.filter((m) => m.role === "user").length;

/** The server stored the message of an attempt when it holds more user messages than before it. */
export function serverHasAttempt(messages: readonly Message[], baselineUserMessages: number): boolean {
  return userMessageCount(messages) > baselineUserMessages;
}

export function attemptAnswered(messages: readonly Message[], baselineUserMessages: number): boolean {
  return serverHasAttempt(messages, baselineUserMessages) && messages.at(-1)?.role === "assistant";
}

export { userMessageCount };
