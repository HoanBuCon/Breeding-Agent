import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { conversation, messagePage } from "./fixtures";
import { apiError, controlledStream, employee, mockBackend, NEVER_ENDING, renderApp, type Handler } from "./harness";

const WHEN = "2026-12-16T08:00:00Z";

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
    "GET /api/conversations/c1": () => conversation(),
    "GET /api/conversations/c1/messages": pagesOf(all, pageSize),
    "GET /api/conversations/c1/events": NEVER_ENDING,
    ...extra,
  });
}

const shownSeqs = () =>
  [...document.querySelectorAll("[data-message]")].map((bubble) =>
    Number(/tin (\d+)/.exec(bubble.textContent ?? "")?.[1]),
  );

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

  it("reports a failure next to the button and loads the page on a retry, keeping what is shown", async () => {
    let failing = true;
    longChat(() => history(8), 3, {
      "GET /api/conversations/c1/messages": (request) => {
        if (failing && request.url.searchParams.has("before_seq"))
          return apiError(500, "internal_error", "Sự cố máy chủ.");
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
});

describe("the reading position", () => {
  const BUBBLE_PX = 100;
  const VIEW_PX = 400;

  /** A log whose height follows its bubbles, so a prepend moves the content as a browser would. */
  function fakeLayout(log: HTMLElement, scrollTop: number) {
    let top = scrollTop;
    Object.defineProperty(log, "scrollHeight", {
      configurable: true,
      get: () => log.querySelectorAll("[data-message]").length * BUBBLE_PX,
    });
    Object.defineProperty(log, "clientHeight", { configurable: true, get: () => VIEW_PX });
    Object.defineProperty(log, "scrollTop", {
      configurable: true,
      get: () => top,
      set: (value: number) => void (top = value),
    });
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
});

describe("a message that arrives while older pages are loaded", () => {
  const append = (all: Stored[], upTo: number) => {
    for (let seq = all.length + 1; seq <= upTo; seq++) {
      all.push({
        seq,
        role: seq % 2 === 1 ? "user" : "assistant",
        content: `tin ${seq}`,
        created_at: WHEN,
        citations: [],
      });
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
});
