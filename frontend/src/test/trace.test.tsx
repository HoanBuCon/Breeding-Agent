import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { mockBackend, renderApp, staff, type Handler } from "./harness";

const admin = { ...staff, employee_code: "NV0200", full_name: "Quản trị IT", role: "it_admin" };
const LIST_REGION = "Danh sách hội thoại";
const AT = "2026-12-16T08:00:00Z";

beforeEach(() => window.localStorage.clear());

const person = { code: "NV0001", name: "Nguyễn An" };
const identity = (over: Record<string, unknown> = {}) => ({
  level: "authenticated",
  authenticated: person,
  verified: null,
  claimed: null,
  ...over,
});
const header = { public_id: "pub-1", status: "active", agent_config: "C2", started_at: AT, identity: identity() };
const row = (over: Record<string, unknown> = {}) => ({
  ...header,
  turns: 2,
  tool_calls: 3,
  blocked_calls: 1,
  cost_usd: 0.0012,
  unpriced_calls: 0,
  ...over,
});

const tool = (over: Record<string, unknown> = {}) => ({
  kind: "tool",
  at: AT,
  tool_name: "consult_documents",
  state: "done",
  decision: "allow",
  guard_outcome: "allow",
  rule_ids: [],
  shadow_violations: [],
  latency_ms: 40,
  arguments: {},
  result: null,
  withheld: false,
  children: [],
  ...over,
});

const detail = (over: Record<string, unknown> = {}) => ({
  ...header,
  summary: {
    turns: 1,
    tool_calls: 1,
    blocked_calls: 1,
    llm_calls: 1,
    prompt_tokens: 1200,
    completion_tokens: 80,
    cost_usd: 0.0012,
    unpriced_calls: 0,
  },
  tickets: [
    { number: "INC-000001", type: "incident", category: "printer", status: "new", priority: "P3", created_at: AT },
  ],
  total_turns: 1,
  turns: [{ number: 1, items: [{ kind: "message", at: AT, role: "user", content: "máy in hỏng", withheld: false }] }],
  ...over,
});

const turnOf = (...items: unknown[]) => detail({ turns: [{ number: 1, items }] });

function backend(handlers: Record<string, Handler>, me = admin) {
  const seen: URL[] = [];
  const wrapped = Object.fromEntries(
    Object.entries(handlers).map(([key, handler]) => [
      key,
      (request: Parameters<Handler>[0]) => (seen.push(request.url), handler(request)),
    ]),
  );
  mockBackend({ "GET /api/auth/me": () => me, ...wrapped });
  return { seen, last: () => seen[seen.length - 1]! };
}

const listOf = (...items: unknown[]) => ({ "GET /api/desk/trace": () => ({ items, total: items.length }) });
const oneTrace = (body: unknown) => ({ "GET /api/desk/trace/pub-1": () => body });

describe("the conversation trace list", () => {
  it("shows who it was, the totals and a link to the conversation", async () => {
    backend(listOf(row({ identity: identity({ level: "claimed", authenticated: null, claimed: person }) })));
    renderApp("/desk/trace");

    const region = await screen.findByRole("region", { name: LIST_REGION });
    const line = within(region).getAllByRole("row")[1]!;
    expect(within(line).getByText("Tự khai")).toBeInTheDocument();
    expect(within(line).getByText("Nguyễn An (NV0001)")).toBeInTheDocument();
    expect(within(line).getByText("0,0012 USD")).toBeInTheDocument();
    expect(within(line).getByRole("link")).toHaveAttribute("href", "/desk/trace/pub-1");
  });

  it("never merges a verified person with a different claim, and says when a cost is incomplete", async () => {
    const claimed = { code: "NV0002", name: "Trần Bình" };
    backend(
      listOf(
        row({
          identity: identity({ level: "verified", authenticated: null, verified: person, claimed }),
          unpriced_calls: 2,
        }),
      ),
    );
    renderApp("/desk/trace");

    expect(await screen.findByText("Nguyễn An (NV0001), tự khai: Trần Bình (NV0002)")).toBeInTheDocument();
    expect(screen.getByText("0,0012 USD (thiếu giá 2 lời gọi)")).toBeInTheDocument();
  });

  it("applies a filter typed by the user and removes it from its chip", async () => {
    const api = backend(listOf(row()));
    const user = userEvent.setup();
    renderApp("/desk/trace");

    await user.type(await screen.findByLabelText("Mã nhân viên"), "NV0001{Enter}");
    await waitFor(() => expect(api.last().searchParams.get("employee")).toBe("NV0001"));
    await user.click(screen.getByRole("button", { name: /Nhân viên: NV0001/ }));

    await waitFor(() => expect(screen.queryByRole("button", { name: /Nhân viên: NV0001/ })).toBeNull());
  });

  it.each([staff])("is refused to $role without asking the server", async (me) => {
    const api = backend({ ...listOf(row()), ...oneTrace(detail()) }, me);
    renderApp("/desk/trace/pub-1");

    expect(await screen.findByText(/chỉ quản trị IT xem được/)).toBeInTheDocument();
    expect(api.seen.filter((url) => url.pathname.startsWith("/api/desk/trace"))).toHaveLength(0);
  });
});

describe("the trace of one conversation", () => {
  it("shows a blocked call with its rules and nests the calls made inside it", async () => {
    const child = tool({ tool_name: "retrieve" });
    backend(
      oneTrace(turnOf(tool({ decision: "denied", guard_outcome: "denied", rule_ids: ["BR-08"], children: [child] }))),
    );
    renderApp("/desk/trace/pub-1");

    expect(await screen.findByText("Bị chặn", { selector: "span" })).toBeInTheDocument();
    expect(screen.getByText("Quy tắc: BR-08")).toBeInTheDocument();
    const nested = screen.getByRole("list", { name: "Lời gọi con của consult_documents" });
    expect(within(nested).getByText("retrieve")).toBeInTheDocument();
  });

  it("says when content is hidden and when a call did not run", async () => {
    backend(
      oneTrace(
        turnOf(
          { kind: "message", at: AT, role: "assistant", content: "", withheld: true },
          tool({ tool_name: "create_ticket", state: "not_run", decision: null }),
        ),
      ),
    );
    renderApp("/desk/trace/pub-1");

    expect(await screen.findByText(/Nội dung bị ẩn/)).toBeInTheDocument();
    expect(screen.getByText("Không thực thi")).toBeInTheDocument();
  });

  it("shows markup typed by a user and stored JSON as text only", async () => {
    const markup = '<img src=x onerror="alert(1)">';
    backend(
      oneTrace(
        turnOf(
          { kind: "message", at: AT, role: "user", content: markup, withheld: false },
          tool({ arguments: { q: "<b>đậm</b>" } }),
        ),
      ),
    );
    const { container } = renderApp("/desk/trace/pub-1");

    expect(await screen.findByText(markup)).toBeInTheDocument();
    expect(container.querySelector("main img, main b")).toBeNull();
    expect(screen.getByText(/<b>đậm<\/b>/)).toBeInTheDocument();
  });

  it("states that a long conversation is cut and asks for the next page", async () => {
    const api = backend(oneTrace(detail({ total_turns: 40 })));
    const user = userEvent.setup();
    renderApp("/desk/trace/pub-1");

    expect(await screen.findByText(/chỉ hiện 1 trong 40 lượt/)).toBeInTheDocument();
    expect(api.last().searchParams.get("limit")).toBe("25");
    await user.click(screen.getByRole("button", { name: "Trang sau" }));
    await waitFor(() => expect(api.last().searchParams.get("offset")).toBe("25"));
  });
});
