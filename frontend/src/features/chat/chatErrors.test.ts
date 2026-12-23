import { describe, expect, it } from "vitest";
import { ApiError } from "@/api/client";
import { attemptAnswered, chatErrorView, isAbort, newestSeq, serverHasAttempt } from "./chatErrors";

const message = (seq: number, role: string) =>
  ({ seq, role, content: "x", created_at: "2026-12-16T08:00:00Z" }) as never;

describe("chatErrorView", () => {
  it("offers a retry when the network is gone", () => {
    expect(chatErrorView(new TypeError("Failed to fetch")).action).toBe("retry");
  });
  it("keeps the busy answer free of any action", () => {
    expect(chatErrorView(new ApiError(409, "conversation_busy", "busy"))).toMatchObject({ action: "none" });
  });
  it("offers login or a new conversation at the anonymous turn limit", () => {
    expect(chatErrorView(new ApiError(429, "turn_limit_reached", "x")).action).toBe("login_or_new");
  });
  it("tells a rate limit apart from the turn limit and keeps the server's words", () => {
    const view = chatErrorView(new ApiError(429, "conversation_rate_limited", "Quá nhanh."));
    expect(view).toEqual({ message: "Quá nhanh.", action: "none" });
  });
  it("offers a new conversation when the conversation has ended", () => {
    expect(chatErrorView(new ApiError(409, "conversation_closed", "x")).action).toBe("new_conversation");
  });
  it("shows the server's message for anything else", () => {
    expect(chatErrorView(new ApiError(500, "internal_error", "Sự cố."))).toEqual({ message: "Sự cố.", action: "none" });
  });
});

describe("attempt tracking", () => {
  it("finds the stored message by a user message newer than the last seq known before sending", () => {
    expect(serverHasAttempt([message(1, "user")], 0)).toBe(true);
    expect(serverHasAttempt([message(1, "user")], 1)).toBe(false);
  });
  it("does not mistake an older stored message, nor an answer, for the attempt", () => {
    expect(serverHasAttempt([message(8, "user"), message(9, "assistant")], 9)).toBe(false);
    expect(serverHasAttempt([message(8, "user"), message(9, "assistant")], 7)).toBe(true);
    expect(serverHasAttempt([message(9, "assistant")], 7)).toBe(false);
  });
  it("works on a partial history, where the user messages loaded are not all of them", () => {
    const newestPage = [message(401, "user"), message(402, "assistant"), message(403, "user")];
    expect(serverHasAttempt(newestPage, 402)).toBe(true);
    expect(serverHasAttempt(newestPage, 403)).toBe(false);
  });
  it("calls an attempt answered only when an assistant message follows the stored one", () => {
    expect(attemptAnswered([message(1, "user")], 0)).toBe(false);
    expect(attemptAnswered([message(1, "user"), message(2, "assistant")], 0)).toBe(true);
    expect(attemptAnswered([message(1, "user"), message(2, "assistant")], 1)).toBe(false);
    expect(attemptAnswered([message(5, "assistant"), message(6, "user")], 5)).toBe(false);
  });
  it("knows the newest seq of a history, 0 when it is empty", () => {
    expect(newestSeq([message(3, "user"), message(7, "assistant")])).toBe(7);
    expect(newestSeq([])).toBe(0);
  });
  it("recognises an aborted request", () => {
    expect(isAbort(new DOMException("x", "AbortError"))).toBe(true);
    expect(isAbort(new TypeError("x"))).toBe(false);
  });
});
