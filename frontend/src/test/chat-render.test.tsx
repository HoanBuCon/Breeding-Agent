import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { messagePage } from "./fixtures";
import { controlledStream, employee, mockBackend, renderApp } from "./harness";

const renders = vi.hoisted(() => ({ count: 0 }));

vi.mock("@/components/SafeMarkdown", () => ({
  SafeMarkdown: ({ text }: { text: string }) => {
    renders.count += 1;
    return <p>{text}</p>;
  },
}));

describe("chat log rendering", () => {
  it("does not render the messages again when only a progress label or a notice arrives", async () => {
    const stream = controlledStream();
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/conversations": () => [],
      "GET /api/conversations/c1": () => ({
        public_id: "c1",
        status: "active",
        identity_level: "unverified",
        started_at: "2026-12-16T08:00:00Z",
        awaiting_otp: false,
        last_event_id: 0,
        first_unreported_event_id: null,
      }),
      "GET /api/conversations/c1/messages": () =>
        messagePage([
          { seq: 1, role: "user", content: "chào", created_at: "2026-12-16T08:00:00Z" },
          { seq: 2, role: "assistant", content: "Xin chào.", created_at: "2026-12-16T08:00:01Z", citations: [] },
        ]),
      "GET /api/conversations/c1/events": () => stream.response(),
    });
    renderApp("/chat/c1");
    await screen.findByText("Xin chào.");
    const settled = renders.count;

    stream.send(
      'event: ticket_status_changed\nid: 5\ndata: {"type":"ticket_status_changed","ticket_number":"INC-000123","to_status":"resolved"}\n\n',
    );
    await screen.findByText(/INC-000123/);
    stream.send('event: progress\ndata: {"type":"progress","label":"Đang tra cứu tài liệu..."}\n\n');
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(renders.count).toBe(settled);
  });
});
