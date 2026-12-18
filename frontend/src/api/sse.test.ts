import { describe, expect, it, vi } from "vitest";
import { openConversationStream, SseParser, type StreamEvent } from "./sse";

function streamOf(...chunks: string[]): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(encoder.encode(chunk)));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

const instantSleep = () => Promise.resolve();

async function until(condition: () => boolean): Promise<void> {
  for (let i = 0; i < 200 && !condition(); i += 1) await new Promise((r) => setTimeout(r, 5));
  expect(condition()).toBe(true);
}

describe("SseParser", () => {
  it("reads events split across chunks and ignores comments", () => {
    const parser = new SseParser();
    const first = parser.push('retry: 3000\n\n: keep-alive\n\nevent: progress\ndata: {"step":');
    const second = parser.push('"tool_call"}\n\nevent: approval_decided\nid: 12\ndata: {"outcome":"executed"}\n\n');
    expect(first).toEqual([]);
    expect(second.map((e) => [e.name, e.id])).toEqual([
      ["progress", null],
      ["approval_decided", "12"],
    ]);
    expect(second[0]?.data).toEqual({ step: "tool_call" });
    expect(parser.retryMs).toBe(3000);
  });

  it("accepts CRLF line endings", () => {
    const events = new SseParser().push('event: reply\r\ndata: {"reply":"x"}\r\n\r\n');
    expect(events).toHaveLength(1);
    expect(events[0]?.data).toEqual({ reply: "x" });
  });
});

describe("openConversationStream", () => {
  it("reconnects with Last-Event-ID of the last outbox event", async () => {
    const seen: StreamEvent[] = [];
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        streamOf('event: approval_decided\nid: 7\ndata: {"outcome":"executed"}\n\n'),
      )
      .mockResolvedValueOnce(
        streamOf('event: progress\ndata: {"step":"x"}\n\nevent: approval_decided\nid: 9\ndata: {}\n\n'),
      )
      .mockImplementation(() => new Promise<Response>(() => undefined));
    vi.stubGlobal("fetch", fetchMock);

    const stream = openConversationStream("abc", {
      onEvent: (event) => seen.push(event),
      sleep: instantSleep,
    });
    await until(() => fetchMock.mock.calls.length >= 3);
    stream.close();

    const headerOf = (call: number) =>
      (fetchMock.mock.calls[call]?.[1]?.headers as Record<string, string>)["Last-Event-ID"];
    expect(headerOf(0)).toBeUndefined();
    expect(headerOf(1)).toBe("7");
    expect(headerOf(2)).toBe("9");
    expect(fetchMock.mock.calls[0]?.[1]?.credentials).toBe("include");
    expect(seen.map((e) => e.name)).toEqual(["approval_decided", "progress", "approval_decided"]);
  });

  it("does not move the cursor on progress events, which have no id", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(streamOf('event: progress\ndata: {"step":"x"}\n\n'))
      .mockImplementation(() => new Promise<Response>(() => undefined));
    vi.stubGlobal("fetch", fetchMock);
    const stream = openConversationStream("abc", { onEvent: () => undefined, sleep: instantSleep });
    await until(() => fetchMock.mock.calls.length >= 2);
    stream.close();
    const headers = fetchMock.mock.calls[1]?.[1]?.headers as Record<string, string>;
    expect(headers["Last-Event-ID"]).toBeUndefined();
  });

  it("keeps retrying after a network error and a 500", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockRejectedValueOnce(new TypeError("network"))
      .mockResolvedValueOnce(new Response("", { status: 500 }))
      .mockResolvedValueOnce(streamOf('event: reply\ndata: {"reply":"ok"}\n\n'))
      .mockImplementation(() => new Promise<Response>(() => undefined));
    vi.stubGlobal("fetch", fetchMock);
    const seen: StreamEvent[] = [];
    const stream = openConversationStream("abc", {
      onEvent: (event) => seen.push(event),
      sleep: instantSleep,
    });
    await until(() => seen.length === 1);
    stream.close();
    expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(3);
  });

  it("stops for good on 404 and reports it", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(new Response("", { status: 404 }));
    vi.stubGlobal("fetch", fetchMock);
    const onFatal = vi.fn();
    openConversationStream("abc", { onEvent: () => undefined, onFatal, sleep: instantSleep });
    await until(() => onFatal.mock.calls.length === 1);
    await new Promise((r) => setTimeout(r, 30));
    expect(onFatal).toHaveBeenCalledWith(404);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("starts the first request after the given id and sends no query without one", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(() => new Promise<Response>(() => undefined));
    vi.stubGlobal("fetch", fetchMock);
    openConversationStream("abc", { onEvent: () => undefined, afterId: 0, sleep: instantSleep }).close();
    openConversationStream("abc", { onEvent: () => undefined, afterId: 41, sleep: instantSleep }).close();
    openConversationStream("abc", { onEvent: () => undefined, sleep: instantSleep }).close();
    expect(fetchMock.mock.calls.map((call) => call[0])).toEqual([
      "/api/conversations/abc/events?after_id=0",
      "/api/conversations/abc/events?after_id=41",
      "/api/conversations/abc/events",
    ]);
  });
});
