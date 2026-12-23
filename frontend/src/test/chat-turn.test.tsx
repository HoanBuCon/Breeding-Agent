import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { conversation, messagePage } from "./fixtures";
import { apiError, controlledStream, employee, mockBackend, NEVER_ENDING, renderApp, type Handler } from "./harness";

const WHEN = "2026-12-16T08:00:00Z";

const userMessage = (seq: number, content: string) => ({ seq, role: "user", content, created_at: WHEN });
const assistantMessage = (seq: number, content: string) => ({
  seq,
  role: "assistant",
  content,
  created_at: WHEN,
  citations: [],
});

function chatBackend(extra: Record<string, Handler> = {}, loggedIn = true) {
  return mockBackend({
    "GET /api/auth/me": () => (loggedIn ? employee : apiError(401, "not_authenticated", "x")),
    "GET /api/conversations": () => [],
    "GET /api/conversations/c1": () => conversation(),
    "GET /api/conversations/c1/messages": () => messagePage([]),
    "GET /api/conversations/c1/events": NEVER_ENDING,
    ...extra,
  });
}

/** Makes sending a message wait until the browser aborts it, as a slow turn does. */
const sendSignals: AbortSignal[] = [];

function hangSends(fetchMock: ReturnType<typeof mockBackend>["fetchMock"]) {
  sendSignals.length = 0;
  const original = fetchMock.getMockImplementation()!;
  fetchMock.mockImplementation((input, init) => {
    if (String(input).endsWith("/messages") && init?.method === "POST") {
      if (init.signal) sendSignals.push(init.signal);
      return new Promise<Response>((_, reject) => {
        init.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
      });
    }
    return original(input, init);
  });
}

const posts = (backend: ReturnType<typeof mockBackend>) =>
  backend.calls.filter((call) => call.method === "POST" && call.path.endsWith("/messages"));
const messageLoads = (backend: ReturnType<typeof mockBackend>) =>
  backend.calls.filter((call) => call.method === "GET" && call.path.endsWith("/c1/messages")).length;

async function typeAndSend(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.type(await screen.findByLabelText("Tin nhắn"), `${text}{Enter}`);
}

describe("stopping the wait", () => {
  it("says the agent keeps working, shows no error, and leaves the box empty", async () => {
    const backend = chatBackend();
    hangSends(backend.fetchMock);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "mở khóa giúp tôi");
    await user.click(await screen.findByRole("button", { name: "Dừng chờ" }));

    expect(await screen.findByText(/Đã ngừng chờ. Trợ lý vẫn đang xử lý yêu cầu/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByLabelText("Tin nhắn")).toHaveValue("");
    expect(screen.getByText("mở khóa giúp tôi")).toBeInTheDocument();
    expect(sendSignals).toHaveLength(1);
    expect(sendSignals[0]?.aborted).toBe(true);
  });

  it("clears the note on a reply that stores no message, such as a request for a code", async () => {
    const stream = controlledStream();
    const backend = chatBackend({ "GET /api/conversations/c1/events": () => stream.response() });
    hangSends(backend.fetchMock);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "xác minh giúp tôi");
    await user.click(await screen.findByRole("button", { name: "Dừng chờ" }));
    await screen.findByText(/Đã ngừng chờ/);
    stream.send('event: reply\ndata: {"type":"reply","reply":null,"ui_action":"otp_input"}\n\n');
    await waitFor(() => expect(screen.queryByText(/Đã ngừng chờ/)).toBeNull());
  });

  it("drops the note and reloads the messages when the stream delivers the reply", async () => {
    const stream = controlledStream();
    let stored = false;
    const backend = chatBackend({
      "GET /api/conversations/c1/events": () => stream.response(),
      "GET /api/conversations/c1/messages": () =>
        messagePage(stored ? [userMessage(1, "mở khóa giúp tôi"), assistantMessage(2, "Đã mở khóa.")] : []),
    });
    hangSends(backend.fetchMock);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "mở khóa giúp tôi");
    await user.click(await screen.findByRole("button", { name: "Dừng chờ" }));
    await screen.findByText(/Đã ngừng chờ/);

    const loadsBefore = messageLoads(backend);
    stored = true;
    stream.send('event: reply\ndata: {"type":"reply","reply":"Đã mở khóa.","ui_action":null}\n\n');
    expect(await screen.findByText("Đã mở khóa.")).toBeInTheDocument();
    expect(screen.queryByText(/Đã ngừng chờ/)).toBeNull();
    expect(messageLoads(backend)).toBeGreaterThan(loadsBefore);
    expect(screen.getAllByText("mở khóa giúp tôi")).toHaveLength(1);
  });

  it("offers a manual reload that clears the note once the answer is stored", async () => {
    let stored = false;
    const backend = chatBackend({
      "GET /api/conversations/c1/messages": () =>
        messagePage(stored ? [userMessage(1, "chào"), assistantMessage(2, "Xin chào.")] : []),
    });
    hangSends(backend.fetchMock);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "chào");
    await user.click(await screen.findByRole("button", { name: "Dừng chờ" }));
    stored = true;
    await user.click(await screen.findByRole("button", { name: "Tải lại tin nhắn" }));
    expect(await screen.findByText("Xin chào.")).toBeInTheDocument();
    expect(screen.queryByText(/Đã ngừng chờ/)).toBeNull();
  });

  it("answers 409 to a message sent while the old turn still runs, and keeps the typed text", async () => {
    const backend = chatBackend();
    const original = backend.fetchMock.getMockImplementation()!;
    let first = true;
    backend.fetchMock.mockImplementation((input, init) => {
      if (String(input).endsWith("/messages") && init?.method === "POST") {
        if (first) {
          first = false;
          return new Promise<Response>((_, reject) => {
            init.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
          });
        }
        return Promise.resolve(apiError(409, "conversation_busy", "busy"));
      }
      return original(input, init);
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "một");
    await user.click(await screen.findByRole("button", { name: "Dừng chờ" }));
    await typeAndSend(user, "hai");
    expect(await screen.findByRole("alert")).toHaveTextContent(/vẫn đang xử lý tin nhắn trước/);
    expect(screen.getByLabelText("Tin nhắn")).toHaveValue("hai");
  });
});

describe("a message on its way", () => {
  it("shows once when the stream reloads the messages before the request answers", async () => {
    const stream = controlledStream();
    let stored = false;
    const backend = chatBackend({
      "GET /api/conversations/c1/events": () => stream.response(),
      "GET /api/conversations/c1/messages": () =>
        messagePage(stored ? [userMessage(1, "mở khóa giúp tôi"), assistantMessage(2, "Đã mở khóa.")] : []),
    });
    hangSends(backend.fetchMock);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "mở khóa giúp tôi");
    await screen.findByRole("button", { name: "Dừng chờ" });
    stored = true;
    stream.send('event: reply\ndata: {"type":"reply","reply":"Đã mở khóa.","ui_action":null}\n\n');
    expect(await screen.findByText("Đã mở khóa.")).toBeInTheDocument();
    expect(screen.getAllByText("mở khóa giúp tôi")).toHaveLength(1);
  });
});

describe("waiting label", () => {
  it("is specific before the first step arrives, then follows the stream", async () => {
    const stream = controlledStream();
    const backend = chatBackend({ "GET /api/conversations/c1/events": () => stream.response() });
    hangSends(backend.fetchMock);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "xin chào");
    expect(await screen.findByText("Trợ lý đang đọc yêu cầu của bạn...")).toBeInTheDocument();
    stream.send('event: progress\ndata: {"type":"progress","label":"Đang tra cứu tài liệu..."}\n\n');
    expect(await screen.findByText("Đang tra cứu tài liệu...")).toBeInTheDocument();
    expect(screen.queryByText("Trợ lý đang đọc yêu cầu của bạn...")).toBeNull();
  });
});

describe("errors by kind", () => {
  it("retries after a lost network without sending twice when the server never got it", async () => {
    let failNext = true;
    const backend = chatBackend({ "POST /api/conversations/c1/messages": () => ({ reply: "ok", ui_action: null }) });
    const original = backend.fetchMock.getMockImplementation()!;
    backend.fetchMock.mockImplementation((input, init) => {
      if (failNext && String(input).endsWith("/messages") && init?.method === "POST") {
        failNext = false;
        return Promise.reject(new TypeError("Failed to fetch"));
      }
      return original(input, init);
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "chào");
    expect(await screen.findByRole("alert")).toHaveTextContent("mất kết nối mạng");
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(posts(backend)).toHaveLength(1));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull());
    expect(screen.getByLabelText("Tin nhắn")).toHaveValue("");
  });

  it("does not send again when the lost request had reached the server", async () => {
    let reached = false;
    const backend = chatBackend({
      "GET /api/conversations/c1/messages": () => messagePage(reached ? [userMessage(1, "chào")] : []),
      "POST /api/conversations/c1/messages": () => ({ reply: "ok", ui_action: null }),
    });
    const original = backend.fetchMock.getMockImplementation()!;
    backend.fetchMock.mockImplementation((input, init) => {
      if (String(input).endsWith("/messages") && init?.method === "POST") {
        reached = true;
        return Promise.reject(new TypeError("Failed to fetch"));
      }
      return original(input, init);
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "chào");
    await user.click(await screen.findByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText(/Tin nhắn đã tới máy chủ/)).toBeInTheDocument();
    expect(posts(backend)).toHaveLength(0);
  });

  it("offers login and a new conversation at the anonymous turn limit, and keeps the text", async () => {
    chatBackend(
      { "POST /api/conversations/c1/messages": () => apiError(429, "turn_limit_reached", "Đã đạt giới hạn.") },
      false,
    );
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "thêm một câu");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/giới hạn số lượt/);
    expect(within(alert).getByRole("link", { name: "Đăng nhập" })).toHaveAttribute("href", "/login");
    expect(within(alert).getByRole("button", { name: "Mở hội thoại mới" })).toBeInTheDocument();
    expect(screen.getByLabelText("Tin nhắn")).toHaveValue("thêm một câu");
  });

  it("shows the quota message of a rate limit with no extra action", async () => {
    chatBackend({
      "POST /api/conversations/c1/messages": () => apiError(429, "conversation_rate_limited", "Bạn gửi quá nhanh."),
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "a");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Bạn gửi quá nhanh.");
    expect(within(alert).queryByRole("button")).toBeNull();
  });

  it("marks a conversation that ended and offers a new one", async () => {
    let closed = false;
    chatBackend({
      "GET /api/conversations/c1": () => conversation({ status: closed ? "closed" : "active" }),
      "POST /api/conversations/c1/messages": () => {
        closed = true;
        return apiError(409, "conversation_closed", "Hội thoại này đã kết thúc.");
      },
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "a");
    expect(await screen.findByRole("button", { name: "Mở hội thoại mới" })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByLabelText("Tin nhắn")).toBeNull());
  });
});

describe("sending", () => {
  it("keeps the send button enabled when empty and reports the empty message at the box", async () => {
    const backend = chatBackend();
    const user = userEvent.setup();
    renderApp("/chat/c1");
    const send = await screen.findByRole("button", { name: "Gửi tin nhắn" });
    expect(send).toBeEnabled();
    await user.click(send);
    const box = screen.getByLabelText("Tin nhắn");
    expect(box).toHaveAttribute("aria-invalid", "true");
    expect(box).toHaveAccessibleDescription(/^Hãy nhập nội dung tin nhắn\./);
    expect(box).toHaveFocus();
    expect(posts(backend)).toHaveLength(0);
    await user.type(box, "a");
    expect(box).not.toHaveAttribute("aria-invalid", "true");
  });

  it("disables the button only while a message is on its way", async () => {
    const backend = chatBackend();
    hangSends(backend.fetchMock);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "xin chào");
    expect(await screen.findByRole("button", { name: "Gửi tin nhắn" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Dừng chờ" }));
    expect(screen.getByRole("button", { name: "Gửi tin nhắn" })).toBeEnabled();
  });

  it("takes no second message by Enter while the first is on its way, and keeps its text", async () => {
    const backend = chatBackend();
    hangSends(backend.fetchMock);
    const user = userEvent.setup();
    renderApp("/chat/c1");
    await typeAndSend(user, "tin một");
    await screen.findByRole("button", { name: "Dừng chờ" });
    await typeAndSend(user, "tin hai");
    expect(sendSignals).toHaveLength(1);
    expect(screen.getByLabelText("Tin nhắn")).toHaveValue("tin hai");
  });
});

describe("a refresh that fails", () => {
  it("says so above the messages it keeps, and a retry clears it", async () => {
    const stream = controlledStream();
    let down = false;
    chatBackend({
      "GET /api/conversations/c1/events": () => stream.response(),
      "GET /api/conversations/c1/messages": () =>
        down ? apiError(500, "internal_error", "Lỗi máy chủ") : messagePage([userMessage(1, "chào")]),
    });
    renderApp("/chat/c1");
    await screen.findByText("chào");
    down = true;
    stream.send('event: reply\ndata: {"type":"reply","reply":"x","ui_action":null}\n\n');
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Không tải được dữ liệu");
    expect(screen.getByText("chào")).toBeInTheDocument();
    down = false;
    await userEvent.setup().click(within(alert).getByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  });
});

describe("scrolling", () => {
  function fakeLayout(log: HTMLElement, scrollTop: number) {
    let top = scrollTop;
    Object.defineProperty(log, "scrollHeight", { configurable: true, get: () => 1000 });
    Object.defineProperty(log, "clientHeight", { configurable: true, get: () => 400 });
    Object.defineProperty(log, "scrollTop", {
      configurable: true,
      get: () => top,
      set: (value: number) => void (top = value),
    });
  }
  const replyEvent = 'event: reply\ndata: {"type":"reply","reply":"x","ui_action":null}\n\n';

  async function setup(startAt: number) {
    const stream = controlledStream();
    let list = [userMessage(1, "chào")];
    chatBackend({
      "GET /api/conversations/c1/events": () => stream.response(),
      "GET /api/conversations/c1/messages": () => messagePage(list),
    });
    renderApp("/chat/c1");
    const log = await screen.findByRole("log");
    await screen.findByText("chào");
    fakeLayout(log, startAt);
    fireEvent.scroll(log);
    const arrive = async (text: string) => {
      list = [...list, assistantMessage(list.length + 1, text)];
      stream.send(replyEvent);
      await screen.findByText(text);
    };
    return { log, arrive };
  }

  it("follows new messages at 80 px from the end", async () => {
    const { log, arrive } = await setup(520);
    await arrive("câu trả lời một");
    expect(log.scrollTop).toBe(1000);
    expect(screen.queryByRole("button", { name: /Tin mới/ })).toBeNull();
  });

  it("stays put and offers 'Tin mới' at 81 px, and the button goes to the end", async () => {
    const { log, arrive } = await setup(519);
    await arrive("câu trả lời hai");
    expect(log.scrollTop).toBe(519);
    const jump = await screen.findByRole("button", { name: /Tin mới/ });
    await userEvent.setup().click(jump);
    expect(log.scrollTop).toBe(1000);
    expect(screen.queryByRole("button", { name: /Tin mới/ })).toBeNull();
  });

  it("always takes the sender to the end after their own message", async () => {
    const { log } = await setup(0);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Tin nhắn"), "tin của tôi{Enter}");
    await waitFor(() => expect(log.scrollTop).toBe(1000));
  });

  it("does so when the message leaves, not when the answer comes", async () => {
    const backend = chatBackend({ "GET /api/conversations/c1/messages": () => messagePage([userMessage(1, "chào")]) });
    hangSends(backend.fetchMock);
    renderApp("/chat/c1");
    const log = await screen.findByRole("log");
    await screen.findByText("chào");
    fakeLayout(log, 0);
    fireEvent.scroll(log);
    await typeAndSend(userEvent.setup(), "tin của tôi");
    await screen.findByRole("button", { name: "Dừng chờ" });
    expect(log.scrollTop).toBe(1000);
  });
});

describe("system banners", () => {
  it("shows a lost live connection once, with a way to reload", async () => {
    const backend = chatBackend({ "GET /api/conversations/c1/events": () => apiError(404, "not_found", "x") });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    const banner = await screen.findByText(/Mất kết nối cập nhật trực tiếp/);
    expect(screen.getAllByText(/Mất kết nối cập nhật trực tiếp/)).toHaveLength(1);
    const before = messageLoads(backend);
    await user.click(within(banner.parentElement as HTMLElement).getByRole("button", { name: "Tải lại tin nhắn" }));
    await waitFor(() => expect(messageLoads(backend)).toBeGreaterThan(before));
  });
});

describe("talking to a technician", () => {
  it("shows the stored answer once per press, with one ticket card", async () => {
    const answer = "Đã chuyển cho kỹ thuật viên, ticket INQ-000001.";
    const stored: ReturnType<typeof assistantMessage>[] = [];
    chatBackend({
      "GET /api/conversations/c1/messages": () => messagePage(stored),
      "POST /api/conversations/c1/handoff": () => {
        stored.push(assistantMessage(stored.length + 1, answer));
        return { reply: answer, ticket_number: "INQ-000001" };
      },
    });
    const user = userEvent.setup();
    renderApp("/chat/c1");
    const press = async () => user.click(await screen.findByRole("button", { name: "Gặp kỹ thuật viên" }));

    // The ticket number in the answer is a link, so its text is spread over several elements.
    const answers = () =>
      // Each bubble starts with the name of the speaker.
      [...document.querySelectorAll('[data-message="assistant"]')].filter(
        (bubble) => bubble.textContent?.trim() === `Trợ lý AI${answer}`,
      );
    await press();
    expect(await screen.findByRole("link", { name: "Xem ticket INQ-000001" })).toBeInTheDocument();
    await waitFor(() => expect(answers()).toHaveLength(1));

    // Two stored messages with the same text are two messages: both stay visible.
    await press();
    await waitFor(() => expect(answers()).toHaveLength(2));
    expect(screen.getAllByRole("link", { name: "Xem ticket INQ-000001" })).toHaveLength(1);
  });
});
