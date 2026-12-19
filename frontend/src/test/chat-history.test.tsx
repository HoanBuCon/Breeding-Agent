import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { messagePage } from "./fixtures";
import { apiError, controlledStream, employee, mockBackend, renderApp, type Handler } from "./harness";

const WHEN = "2026-12-16T08:00:00Z";
const NEVER_ENDING: Handler = () => new Response(new ReadableStream(), { status: 200 });
const conversation = {
  public_id: "c1",
  status: "active",
  identity_level: "unverified",
  started_at: WHEN,
  awaiting_otp: false,
  last_event_id: 0,
  first_unreported_event_id: null,
};

interface Stored {
  seq: number;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  citations: never[];
}

/** Messages numbered 1..count, user and assistant in turn, the first one from the user. */
function history(count: number): Stored[] {
  return Array.from({ length: count }, (_, index) => {
    const seq = index + 1;
    const role = seq % 2 === 1 ? "user" : "assistant";
    return { seq, role, content: `tin ${seq}`, created_at: WHEN, citations: [] };
  });
}

/** What the server does: the newest `pageSize` messages older than `before_seq`, and whether older ones remain. */
function pagesOf(all: () => Stored[], pageSize: number): Handler {
  return ({ url }) => {
    const before = url.searchParams.get("before_seq");
    const older = all().filter((m) => before === null || m.seq < Number(before));
    const items = older.slice(-pageSize);
    return messagePage(items, older.length > items.length);
  };
}

function longChat(all: () => Stored[], pageSize: number, extra: Record<string, Handler> = {}) {
  return mockBackend({
    "GET /api/auth/me": () => employee,
    "GET /api/conversations": () => [],
    "GET /api/conversations/c1": () => conversation,
    "GET /api/conversations/c1/messages": pagesOf(all, pageSize),
    "GET /api/conversations/c1/events": NEVER_ENDING,
    ...extra,
  });
}

const shownSeqs = () =>
  [...document.querySelectorAll("[data-message]")].map((bubble) => Number(/tin (\d+)/.exec(bubble.textContent ?? "")?.[1]));
const loads = (backend: ReturnType<typeof mockBackend>) =>
  backend.calls.filter((call) => call.method === "GET" && call.path === "/api/conversations/c1/messages").length;

describe("loading older messages", () => {
  it("shows the newest page first, and puts the older page above it when asked", async () => {
    const backend = longChat(() => history(8), 3);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await screen.findByText("tin 8");
    expect(shownSeqs()).toEqual([6, 7, 8]);

    await user.click(screen.getByRole("button", { name: "Xem tin cũ hơn" }));
    await waitFor(() => expect(shownSeqs()).toEqual([3, 4, 5, 6, 7, 8]));
    expect(backend.calls.filter((c) => c.path.endsWith("/messages") && c.method === "GET")).toHaveLength(2);

    await user.click(screen.getByRole("button", { name: "Xem tin cũ hơn" }));
    await waitFor(() => expect(shownSeqs()).toEqual([1, 2, 3, 4, 5, 6, 7, 8]));
    expect(screen.queryByRole("button", { name: "Xem tin cũ hơn" })).toBeNull();
  });

  it("asks for the page before the oldest message it has", async () => {
    const asked: (string | null)[] = [];
    longChat(() => history(8), 3, {
      "GET /api/conversations/c1/messages": (request) => {
        asked.push(request.url.searchParams.get("before_seq"));
        return pagesOf(() => history(8), 3)(request);
      },
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await user.click(await screen.findByRole("button", { name: "Xem tin cũ hơn" }));
    await waitFor(() => expect(shownSeqs()).toEqual([3, 4, 5, 6, 7, 8]));
    expect(asked).toEqual([null, "6"]);
  });

  it("offers nothing when the whole history fits one page", async () => {
    longChat(() => history(3), 3);
    renderApp("/chat/c1");
    await screen.findByText("tin 3");
    expect(screen.queryByRole("button", { name: "Xem tin cũ hơn" })).toBeNull();
  });

  it("shows a loading state on the button, and blocks a second request meanwhile", async () => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const backend = longChat(() => history(8), 3, {
      "GET /api/conversations/c1/messages": async (request) => {
        if (request.url.searchParams.has("before_seq")) await gate;
        return pagesOf(() => history(8), 3)(request);
      },
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    const button = await screen.findByRole("button", { name: "Xem tin cũ hơn" });
    await user.click(button);
    await waitFor(() => expect(button).toBeDisabled());
    await user.click(button);
    release();
    await waitFor(() => expect(shownSeqs()).toEqual([3, 4, 5, 6, 7, 8]));
    expect(loads(backend)).toBe(2);
  });

  it("reports a failure next to the button and loads the page on a retry, keeping what is shown", async () => {
    let failing = true;
    longChat(() => history(8), 3, {
      "GET /api/conversations/c1/messages": (request) => {
        if (failing && request.url.searchParams.has("before_seq")) return apiError(500, "internal_error", "Sự cố máy chủ.");
        return pagesOf(() => history(8), 3)(request);
      },
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await user.click(await screen.findByRole("button", { name: "Xem tin cũ hơn" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Không tải được tin cũ hơn. Sự cố máy chủ.");
    expect(shownSeqs()).toEqual([6, 7, 8]);
    expect(screen.queryByText("Không tải được dữ liệu")).toBeNull();

    failing = false;
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(shownSeqs()).toEqual([3, 4, 5, 6, 7, 8]));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("marks the older messages as not live, so a screen reader does not read them out", async () => {
    longChat(() => history(8), 3);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await user.click(await screen.findByRole("button", { name: "Xem tin cũ hơn" }));
    const older = (await screen.findByText("tin 3")).closest("[aria-live]");
    expect(older).toHaveAttribute("aria-live", "off");
    expect(screen.getByText("tin 8").closest("[aria-live]")).toHaveAttribute("aria-live", "polite");
  });
});

describe("the reading position", () => {
  const BUBBLE_PX = 100;
  const VIEW_PX = 400;

  /** A log whose height follows its bubbles, so a prepend moves the content as a browser would. */
  function fakeLayout(log: HTMLElement, scrollTop: number) {
    let top = scrollTop;
    Object.defineProperty(log, "scrollHeight", { configurable: true, get: () => log.querySelectorAll("[data-message]").length * BUBBLE_PX });
    Object.defineProperty(log, "clientHeight", { configurable: true, get: () => VIEW_PX });
    Object.defineProperty(log, "scrollTop", { configurable: true, get: () => top, set: (value: number) => void (top = value) });
  }

  it("stays on the message being read when older ones are added above, with no jump to the end", async () => {
    longChat(() => history(12), 4);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    const log = await screen.findByRole("log");
    await screen.findByText("tin 12");
    fakeLayout(log, 150);
    fireEvent.scroll(log);

    await user.click(screen.getByRole("button", { name: "Xem tin cũ hơn" }));
    await waitFor(() => expect(shownSeqs()).toEqual([5, 6, 7, 8, 9, 10, 11, 12]));
    expect(log.scrollTop).toBe(150 + 4 * BUBBLE_PX);
    expect(screen.queryByRole("button", { name: /Tin mới/ })).toBeNull();
  });

  it("keeps the place the person scrolled to while the older page was on its way", async () => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    longChat(() => history(12), 4, {
      "GET /api/conversations/c1/messages": async (request) => {
        if (request.url.searchParams.has("before_seq")) await gate;
        return pagesOf(() => history(12), 4)(request);
      },
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    const log = await screen.findByRole("log");
    await screen.findByText("tin 12");
    fakeLayout(log, 0);
    await user.click(screen.getByRole("button", { name: "Xem tin cũ hơn" }));
    log.scrollTop = 90;
    release();
    await waitFor(() => expect(shownSeqs()).toHaveLength(8));
    expect(log.scrollTop).toBe(90 + 4 * BUBBLE_PX);
  });

  it.each([5, 8])("keeps focus in the history after older messages load, with %i messages in all", async (count) => {
    longChat(() => history(count), 3);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await user.click(await screen.findByRole("button", { name: "Xem tin cũ hơn" }));
    await waitFor(() => expect(shownSeqs().length).toBeGreaterThan(3));
    expect(screen.getByRole("log")).toHaveFocus();
  });

  it("does not follow to the end when older messages are added to a log that is near its end", async () => {
    longChat(() => history(12), 4);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    const log = await screen.findByRole("log");
    await screen.findByText("tin 12");
    const atEnd = 4 * BUBBLE_PX - VIEW_PX;
    fakeLayout(log, atEnd);
    fireEvent.scroll(log);

    await user.click(screen.getByRole("button", { name: "Xem tin cũ hơn" }));
    await waitFor(() => expect(shownSeqs()).toEqual([5, 6, 7, 8, 9, 10, 11, 12]));
    expect(log.scrollTop).toBe(atEnd + 4 * BUBBLE_PX);
  });

  it("still follows a new message at the end after older ones were loaded", async () => {
    const all = history(12);
    const stream = controlledStream();
    longChat(() => all, 4, { "GET /api/conversations/c1/events": () => stream.response() });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    const log = await screen.findByRole("log");
    await screen.findByText("tin 12");
    await user.click(screen.getByRole("button", { name: "Xem tin cũ hơn" }));
    await waitFor(() => expect(shownSeqs()).toHaveLength(8));
    fakeLayout(log, 8 * BUBBLE_PX - VIEW_PX);
    fireEvent.scroll(log);

    all.push({ seq: 13, role: "user", content: "tin 13", created_at: WHEN, citations: [] });
    act(() => stream.send('event: reply\ndata: {"type":"reply","reply":"x","ui_action":null}\n\n'));
    await screen.findByText("tin 13");
    expect(log.scrollTop).toBe(log.scrollHeight);
  });
});

describe("a message that arrives while older pages are loaded", () => {
  const append = (all: Stored[], upTo: number) => {
    for (let seq = all.length + 1; seq <= upTo; seq++) {
      all.push({ seq, role: seq % 2 === 1 ? "user" : "assistant", content: `tin ${seq}`, created_at: WHEN, citations: [] });
    }
  };
  const replyEvent = 'event: reply\ndata: {"type":"reply","reply":"x","ui_action":null}\n\n';

  it("joins the new messages to the loaded ones, with no gap, no repeat, and nothing loaded dropped", async () => {
    const all = history(9);
    const stream = controlledStream();
    longChat(() => all, 3, { "GET /api/conversations/c1/events": () => stream.response() });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await user.click(await screen.findByRole("button", { name: "Xem tin cũ hơn" }));
    await waitFor(() => expect(shownSeqs()).toEqual([4, 5, 6, 7, 8, 9]));

    append(all, 11);
    act(() => stream.send(replyEvent));
    await screen.findByText("tin 11");
    expect(shownSeqs()).toEqual([4, 5, 6, 7, 8, 9, 10, 11]);
    expect(screen.getByRole("button", { name: "Xem tin cũ hơn" })).toBeInTheDocument();
  });

  it("starts again from the newest page, and still offers the older ones, when more arrived than a page holds", async () => {
    const all = history(9);
    const stream = controlledStream();
    longChat(() => all, 3, { "GET /api/conversations/c1/events": () => stream.response() });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await user.click(await screen.findByRole("button", { name: "Xem tin cũ hơn" }));
    await waitFor(() => expect(shownSeqs()).toEqual([4, 5, 6, 7, 8, 9]));

    append(all, 15);
    act(() => stream.send(replyEvent));
    await screen.findByText("tin 15");
    await waitFor(() => expect(shownSeqs()).toEqual([13, 14, 15]));
    await user.click(screen.getByRole("button", { name: "Xem tin cũ hơn" }));
    await waitFor(() => expect(shownSeqs()).toEqual([10, 11, 12, 13, 14, 15]));
  });

  it("keeps a message that arrived while older ones were on their way", async () => {
    const all = history(9);
    const stream = controlledStream();
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    longChat(() => all, 3, {
      "GET /api/conversations/c1/events": () => stream.response(),
      "GET /api/conversations/c1/messages": async (request) => {
        if (request.url.searchParams.has("before_seq")) await gate;
        return pagesOf(() => all, 3)(request);
      },
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await user.click(await screen.findByRole("button", { name: "Xem tin cũ hơn" }));
    append(all, 10);
    act(() => stream.send(replyEvent));
    await screen.findByText("tin 10");
    release();
    await waitFor(() => expect(shownSeqs()).toEqual([4, 5, 6, 7, 8, 9, 10]));
  });
});

describe("sending in a conversation longer than one page", () => {
  const windowOfThree = () => history(5);

  it("shows the message once and posts it once", async () => {
    const all = windowOfThree();
    const backend = longChat(() => all, 3, {
      "POST /api/conversations/c1/messages": () => {
        all.push({ seq: 6, role: "user", content: "tin 6", created_at: WHEN, citations: [] }, { seq: 7, role: "assistant", content: "tin 7", created_at: WHEN, citations: [] });
        return { reply: "ok", ui_action: null };
      },
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await user.type(await screen.findByLabelText("Tin nhắn"), "tin 6{Enter}");
    await screen.findByText("tin 7");
    await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
    expect(shownSeqs().filter((seq) => seq === 6)).toHaveLength(1);
    expect(backend.calls.filter((c) => c.method === "POST" && c.path.endsWith("/messages"))).toHaveLength(1);
  });

  it("does not send again when a lost request had reached the server, though the window holds as many user messages as before", async () => {
    const all = windowOfThree();
    const backend = longChat(() => all, 3);
    const original = backend.fetchMock.getMockImplementation()!;
    let sent = 0;
    backend.fetchMock.mockImplementation((input, init) => {
      if (String(input).endsWith("/messages") && init?.method === "POST") {
        sent++;
        all.push({ seq: 6, role: "user", content: "tin 6", created_at: WHEN, citations: [] });
        return Promise.reject(new TypeError("Failed to fetch"));
      }
      return original(input, init);
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await screen.findByText("tin 5");
    expect(shownSeqs().filter((seq) => seq % 2 === 1)).toHaveLength(2);
    await user.type(screen.getByLabelText("Tin nhắn"), "tin 6{Enter}");
    await user.click(await screen.findByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText(/Tin nhắn đã tới máy chủ/)).toBeInTheDocument();
    expect(sent).toBe(1);
    expect(shownSeqs().filter((seq) => seq === 6)).toHaveLength(1);
  });

  it("sends again after a lost request the server never got, in the same long conversation", async () => {
    const all = windowOfThree();
    const backend = longChat(() => all, 3, { "POST /api/conversations/c1/messages": () => ({ reply: "ok", ui_action: null }) });
    const original = backend.fetchMock.getMockImplementation()!;
    let failNext = true;
    backend.fetchMock.mockImplementation((input, init) => {
      if (failNext && String(input).endsWith("/messages") && init?.method === "POST") {
        failNext = false;
        return Promise.reject(new TypeError("Failed to fetch"));
      }
      return original(input, init);
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await user.type(await screen.findByLabelText("Tin nhắn"), "tin 6{Enter}");
    await user.click(await screen.findByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(backend.calls.filter((c) => c.method === "POST" && c.path.endsWith("/messages"))).toHaveLength(1));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull());
  });

  it("drops the waiting note once the answer is stored, though the window shows only the newest messages", async () => {
    const all = windowOfThree();
    const stream = controlledStream();
    const backend = longChat(() => all, 3, { "GET /api/conversations/c1/events": () => stream.response() });
    const original = backend.fetchMock.getMockImplementation()!;
    backend.fetchMock.mockImplementation((input, init) => {
      if (String(input).endsWith("/messages") && init?.method === "POST") {
        all.push({ seq: 6, role: "user", content: "tin 6", created_at: WHEN, citations: [] });
        return new Promise<Response>((_, reject) => init.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError"))));
      }
      return original(input, init);
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await user.type(await screen.findByLabelText("Tin nhắn"), "tin 6{Enter}");
    await user.click(await screen.findByRole("button", { name: "Dừng chờ" }));
    await screen.findByText(/Đã ngừng chờ/);

    all.push({ seq: 7, role: "assistant", content: "tin 7", created_at: WHEN, citations: [] });
    act(() => stream.send('event: reply\ndata: {"type":"reply","reply":"x","ui_action":null}\n\n'));
    await screen.findByText("tin 7");
    await waitFor(() => expect(screen.queryByText(/Đã ngừng chờ/)).toBeNull());
    expect(shownSeqs().filter((seq) => seq === 6)).toHaveLength(1);
  });
});
