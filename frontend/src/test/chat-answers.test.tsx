import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SafeMarkdown } from "@/components/SafeMarkdown";
import { conversation, messagePage } from "./fixtures";
import { apiError, employee, type Handler, mockBackend, NEVER_ENDING, renderApp } from "./harness";

afterEach(() => vi.restoreAllMocks());

const WHEN = "2026-12-16T08:00:00Z";

const message = (seq: number, role: "user" | "assistant", content: string) => ({
  seq,
  role,
  content,
  created_at: WHEN,
  citations: [],
});

const chatHandlers = (me: Handler, items: readonly unknown[] = []): Record<string, Handler> => ({
  "GET /api/auth/me": me,
  "GET /api/conversations": () => [],
  "GET /api/conversations/c1": () => conversation(),
  "GET /api/conversations/c1/messages": () => messagePage(items),
  "GET /api/conversations/c1/events": NEVER_ENDING,
});

function show(text: string, linkTickets = true) {
  return render(
    <MemoryRouter>
      <SafeMarkdown text={text} linkTickets={linkTickets} />
    </MemoryRouter>,
  );
}

const hrefs = (container: HTMLElement) => [...container.querySelectorAll("a")].map((link) => link.getAttribute("href"));

describe("ticket numbers in an answer", () => {
  it("become links in brackets, at the end of a sentence, in bold, lists and headings", () => {
    const { container } = show(
      "Số ticket là INC-000001. Xem (REQ-000002) và **INQ-000003**, INC-000004\n\n- INC-000005\n\n## REQ-000006\n\n> INC-000007",
    );
    expect(hrefs(container)).toEqual(
      ["INC-000001", "REQ-000002", "INQ-000003", "INC-000004", "INC-000005", "REQ-000006", "INC-000007"].map(
        (n) => `/tickets/${n}`,
      ),
    );
    expect(container.textContent).toContain("(REQ-000002)");
    expect(container.textContent).toContain("INC-000001.");
  });

  it("stay as text in code, in longer codes and with another width or prefix", () => {
    const { container } = show(
      "`INC-000001`\n\n```\nREQ-000002\n```\n\nINC-0000031 XINC-000004 INC-00005 INC-000006-A APR-000007 INC-000008_b mãINC-000009",
    );
    expect(hrefs(container)).toEqual([]);
    expect(container.querySelector("code")?.textContent).toBe("INC-000001");
  });

  it("never nest inside a link the answer already has, nor revive a refused one", () => {
    const { container } = show("[**INC-000001** đây](/tickets/INC-000001) [INC-000002](https://evil.example)");
    expect(hrefs(container)).toEqual(["/tickets/INC-000001"]);
    expect(container.querySelector("a a")).toBeNull();
  });

  it("keep raw HTML as text and citations as labels", () => {
    const { container } = show("<b>INC-000001</b> [KB-023#2] INC-000002");
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelectorAll("[data-citation]")).toHaveLength(1);
    expect(hrefs(container)).toContain("/tickets/INC-000002");
  });

  it("are left alone unless asked for", () => {
    expect(hrefs(show("INC-000001", false).container)).toEqual([]);
    const byDefault = render(
      <MemoryRouter>
        <SafeMarkdown text="INC-000002" />
      </MemoryRouter>,
    );
    expect(hrefs(byDefault.container)).toEqual([]);
  });

  const items = [
    message(1, "user", "Ticket INC-000001 của tôi sao rồi?"),
    message(2, "assistant", "Ticket INC-000001 đang xử lý."),
  ];

  it("link from the loaded history, in the assistant's message only, for a signed-in reader", async () => {
    mockBackend(chatHandlers(() => employee, items));
    renderApp("/chat/c1");
    const link = await screen.findByRole("link", { name: "INC-000001" });
    expect(link).toHaveAttribute("href", "/tickets/INC-000001");
    expect(link.closest("[data-message]")).toHaveAttribute("data-message", "assistant");
    expect(screen.getAllByRole("link", { name: "INC-000001" })).toHaveLength(1);
  });

  it("do not link for a visitor, who has no ticket page", async () => {
    mockBackend(chatHandlers(() => apiError(401, "unauthorized", "Chưa đăng nhập"), items));
    renderApp("/chat/c1");
    await screen.findByText("Ticket INC-000001 đang xử lý.");
    expect(screen.queryByRole("link", { name: "INC-000001" })).toBeNull();
  });
});

function chatBackend(extra: Record<string, Handler> = {}) {
  return mockBackend({
    "GET /api/auth/me": () => employee,
    "GET /api/conversations": () => [],
    "GET /api/conversations/c1": () => conversation(),
    "GET /api/conversations/c1/messages": () => messagePage([]),
    "GET /api/conversations/c1/events": NEVER_ENDING,
    ...extra,
  });
}

const KNOWN_SOURCE = {
  ref: "KB-023#2",
  document_code: "KB-023",
  ord: 2,
  document_title: "Chính sách mật khẩu",
  heading: "Độ dài tối thiểu",
};

describe("chat: sources of an answer", () => {
  const history = (citations: unknown[]) =>
    messagePage([
      { seq: 1, role: "user", content: "Quy định mật khẩu?", created_at: "2026-12-16T08:00:00Z", citations: [] },
      {
        seq: 2,
        role: "assistant",
        content: "Tối thiểu 12 ký tự [KB-023#2] và đổi định kỳ [CS-001#1].",
        created_at: "2026-12-16T08:00:03Z",
        citations,
      },
    ]);

  it("names the document and section for a source the viewer may see, and lists it under the answer", async () => {
    chatBackend({ "GET /api/conversations/c1/messages": () => history([KNOWN_SOURCE]) });
    const view = renderApp("/chat/c1");
    await screen.findByText(/Tối thiểu 12 ký tự/);
    const label = view.container.querySelector("[data-citation='KB-023#2']");
    expect(label).toHaveTextContent("KB-023 · mục 2");
    expect(label).toHaveAttribute("title", "Chính sách mật khẩu - Độ dài tối thiểu");
    const sources = screen.getByRole("region", { name: "Nguồn trích dẫn" });
    expect(within(sources).getByText("Chính sách mật khẩu")).toBeInTheDocument();
    expect(within(sources).getByText("Độ dài tối thiểu")).toBeInTheDocument();
    expect(within(sources).getAllByRole("listitem")).toHaveLength(1);
  });

  it("shows only the code for a source the viewer may not see, and invents no name", async () => {
    chatBackend({ "GET /api/conversations/c1/messages": () => history([KNOWN_SOURCE]) });
    const view = renderApp("/chat/c1");
    await screen.findByText(/Tối thiểu 12 ký tự/);
    const hidden = view.container.querySelector("[data-citation='CS-001#1']");
    expect(hidden).toHaveTextContent("CS-001 · mục 1");
    expect(hidden).toHaveAttribute("title", "CS-001#1");
    expect(view.container.querySelectorAll("[data-citation]")).toHaveLength(2);
  });

  it("shows no source section when the answer has none, and never makes a link from a citation", async () => {
    chatBackend({ "GET /api/conversations/c1/messages": () => history([]) });
    const view = renderApp("/chat/c1");
    await screen.findByText(/Tối thiểu 12 ký tự/);
    expect(screen.queryByRole("region", { name: "Nguồn trích dẫn" })).toBeNull();
    expect(view.container.querySelectorAll("[data-message] a")).toHaveLength(0);
  });

  it("shows the answer with its sources after a turn", async () => {
    const user = userEvent.setup();
    let sent = false;
    chatBackend({
      "POST /api/conversations/c1/messages": () => {
        sent = true;
        return { reply: "ok", ui_action: null };
      },
      "GET /api/conversations/c1/messages": () => (sent ? history([KNOWN_SOURCE]) : messagePage([])),
    });
    renderApp("/chat/c1");
    await user.type(await screen.findByLabelText("Tin nhắn"), "Quy định mật khẩu?{Enter}");
    expect(await screen.findByText("Chính sách mật khẩu")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Trợ lý đang xử lý...")).toBeNull());
  });
});
