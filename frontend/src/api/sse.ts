/**
 * Event stream of one conversation, read with fetch so that the client controls reconnection:
 * the browser's EventSource gives up on any HTTP error and cannot be inspected in tests.
 * The server ends a stream after a few minutes (HO-007); the client then reconnects with
 * `Last-Event-ID` set to the last outbox id it saw, so no outbox event is missed or repeated.
 */

import { API_PREFIX } from "./client";

export interface StreamEvent {
  name: string;
  id: string | null;
  data: Record<string, unknown>;
}

export type StreamHandler = (event: StreamEvent) => void;

export const DEFAULT_RETRY_MS = 3000;
const MAX_RETRY_MS = 30_000;
const EVENT_ID_PATTERN = /^[0-9]{1,18}$/;

/** Splits a byte stream into events. Keeps partial lines between chunks. */
export class SseParser {
  private buffer = "";
  private name = "";
  private id: string | null = null;
  private data: string[] = [];
  retryMs: number | null = null;

  push(chunk: string): StreamEvent[] {
    this.buffer += chunk;
    const events: StreamEvent[] = [];
    let newline = this.nextLineBreak();
    while (newline !== null) {
      const line = this.buffer.slice(0, newline.index);
      this.buffer = this.buffer.slice(newline.index + newline.length);
      const event = this.consumeLine(line);
      if (event) events.push(event);
      newline = this.nextLineBreak();
    }
    return events;
  }

  private nextLineBreak(): { index: number; length: number } | null {
    const match = /\r\n|\n|\r(?!$)/.exec(this.buffer);
    return match ? { index: match.index, length: match[0].length } : null;
  }

  private consumeLine(line: string): StreamEvent | null {
    if (line === "") return this.dispatch();
    if (line.startsWith(":")) return null;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") this.name = value;
    else if (field === "id") this.id = value;
    else if (field === "data") this.data.push(value);
    else if (field === "retry" && /^[0-9]+$/.test(value)) this.retryMs = Number(value);
    return null;
  }

  private dispatch(): StreamEvent | null {
    const hadData = this.data.length > 0;
    const event: StreamEvent | null = hadData
      ? { name: this.name || "message", id: this.id, data: parseData(this.data.join("\n")) }
      : null;
    this.name = "";
    this.data = [];
    // The id of an event without data still moves the cursor in browsers; keep it simple.
    if (!hadData) this.id = null;
    return event;
  }
}

function parseData(text: string): Record<string, unknown> {
  try {
    const parsed: unknown = JSON.parse(text);
    return typeof parsed === "object" && parsed !== null && !Array.isArray(parsed)
      ? (parsed as Record<string, unknown>)
      : { value: parsed };
  } catch {
    return { raw: text };
  }
}

export interface ConversationStreamOptions {
  onEvent: StreamHandler;
  /** The server refused the stream for good (401, 403, 404): reconnecting would not help. */
  onFatal?: (status: number) => void;
  onConnectionChange?: (connected: boolean) => void;
  /** First request only starts after this outbox id; a reconnect uses Last-Event-ID instead, which always wins on the server. */
  afterId?: number;
  /** Overridable in tests. */
  sleep?: (ms: number, signal: AbortSignal) => Promise<void>;
}

export interface ConversationStream {
  close: () => void;
  /** The id sent as `Last-Event-ID` on the next reconnect, or null. */
  lastEventId: () => string | null;
}

function wait(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        resolve();
      },
      { once: true },
    );
  });
}

export function openConversationStream(
  publicId: string,
  options: ConversationStreamOptions,
): ConversationStream {
  const controller = new AbortController();
  const sleep = options.sleep ?? wait;
  let lastId: string | null = null;

  const base = `${API_PREFIX}/conversations/${encodeURIComponent(publicId)}/events`;
  const url = options.afterId === undefined ? base : `${base}?after_id=${options.afterId}`;

  async function readOnce(): Promise<{ retryMs: number | null; fatal: boolean }> {
    // Throws on a non-fatal failure so that the caller backs off.
    const headers: Record<string, string> = { Accept: "text/event-stream" };
    if (lastId !== null) headers["Last-Event-ID"] = lastId;
    const response = await fetch(url, {
      method: "GET",
      credentials: "include",
      headers,
      signal: controller.signal,
    });
    if (!response.ok || !response.body) {
      if (![401, 403, 404].includes(response.status)) {
        throw new Error(`event stream answered ${response.status}`);
      }
      options.onFatal?.(response.status);
      return { retryMs: null, fatal: true };
    }
    options.onConnectionChange?.(true);
    const parser = new SseParser();
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      for (const event of parser.push(value)) {
        if (event.id !== null && EVENT_ID_PATTERN.test(event.id)) lastId = event.id;
        options.onEvent(event);
      }
    }
    return { retryMs: parser.retryMs, fatal: false };
  }

  async function loop(): Promise<void> {
    let failures = 0;
    while (!controller.signal.aborted) {
      let delay: number;
      try {
        const outcome = await readOnce();
        if (outcome.fatal) return;
        failures = 0;
        delay = outcome.retryMs ?? DEFAULT_RETRY_MS;
      } catch {
        if (controller.signal.aborted) return;
        failures += 1;
        delay = Math.min(DEFAULT_RETRY_MS * 2 ** (failures - 1), MAX_RETRY_MS);
      }
      options.onConnectionChange?.(false);
      await sleep(delay, controller.signal);
    }
  }

  void loop();
  return { close: () => controller.abort(), lastEventId: () => lastId };
}
