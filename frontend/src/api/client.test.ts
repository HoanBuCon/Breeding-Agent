import { afterAll, afterEach, describe, expect, it, vi } from "vitest";
import { api } from "./endpoints";
import { ApiError, describeError, onApiSignal, type ApiSignal } from "./client";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function errorBody(code: string, message: string) {
  return { error: { code, message } };
}

function stubFetch(response: Response) {
  const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(response);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function headersOf(fetchMock: ReturnType<typeof stubFetch>): Record<string, string> {
  return fetchMock.mock.calls[0]?.[1]?.headers as Record<string, string>;
}

const signals: ApiSignal[] = [];
const stopListening = onApiSignal((signal) => signals.push(signal));
afterEach(() => {
  signals.length = 0;
});
afterAll(stopListening);

describe("api client requests", () => {
  it("sends cookies on every request, reads included", async () => {
    const fetchMock = stubFetch(json({ status: "ok", demo_mode: true }));
    await api.health();
    expect(fetchMock.mock.calls[0]?.[1]?.credentials).toBe("include");
  });

  it.each([
    ["login", () => api.login("a", "b")],
    ["send message", () => api.sendMessage("c1", "hi")],
    ["otp", () => api.submitOtp("c1", "123456")],
    ["decide", () => api.decide("APR-1", true)],
    ["claim", () => api.deskClaim("INC-1")],
    ["logout", () => api.logout()],
  ])("adds the CSRF header to the state-changing call: %s", async (_name, call) => {
    const fetchMock = stubFetch(json({}));
    await call();
    expect(headersOf(fetchMock)["X-Requested-With"]).toBe("helpdesk-web");
    expect(fetchMock.mock.calls[0]?.[1]?.credentials).toBe("include");
  });

  it("does not add the CSRF header to reads", async () => {
    const fetchMock = stubFetch(json([]));
    await api.myTickets({});
    expect(headersOf(fetchMock)["X-Requested-With"]).toBeUndefined();
  });

  it("sends every filter of a list as a query parameter, repeating status", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockImplementation(async () => json({ items: [], total: 0, pending_count: 0 }));
    vi.stubGlobal("fetch", fetchMock);
    await api.approvals({ status: ["approved", "rejected"], limit: 25, offset: 50 });
    await api.myTickets({ status: "closed", limit: 25, offset: 25 });
    await api.deskQueue({ q: "vpn 100%", mine: true, status: ["new"], limit: 25, offset: 0 });
    const urls = fetchMock.mock.calls.map((call) => String(call[0]));
    expect(urls).toEqual([
      "/api/approvals?status=approved&status=rejected&limit=25&offset=50",
      "/api/tickets?status=closed&limit=25&offset=25",
      "/api/desk/tickets?q=vpn+100%25&mine=true&status=new&limit=25&offset=0",
    ]);
  });

  it("leaves out the filters nobody set", async () => {
    const fetchMock = stubFetch(json({ items: [], total: 0 }));
    await api.deskQueue({ q: undefined, mine: undefined, limit: 25, offset: 0 });
    expect(String(fetchMock.mock.calls[0]?.[0])).toBe("/api/desk/tickets?limit=25&offset=0");
  });

  it("puts the one-time code in the body of the OTP call and nowhere else", async () => {
    const fetchMock = stubFetch(json({ reply: "ok", ui_action: null }));
    await api.submitOtp("c1", "482913");
    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(String(url)).toBe("/api/conversations/c1/otp");
    expect(String(url)).not.toContain("482913");
    expect(init?.body).toBe(JSON.stringify({ code: "482913" }));
  });

  it("repeats the status filter and drops undefined query values", async () => {
    const fetchMock = stubFetch(json({ items: [], total: 0 }));
    await api.deskQueue({ status: ["new", "triaged"], priority: undefined, limit: 20 });
    expect(String(fetchMock.mock.calls[0]?.[0])).toBe("/api/desk/tickets?status=new&status=triaged&limit=20");
  });

  it("encodes path parameters", async () => {
    const fetchMock = stubFetch(json({}));
    await api.myTicket("../x");
    expect(String(fetchMock.mock.calls[0]?.[0])).toBe("/api/tickets/..%2Fx");
  });

  it("treats a 204 answer as no content", async () => {
    stubFetch(new Response(null, { status: 204 }));
    await expect(api.logout()).resolves.toBeUndefined();
  });
});

describe("api client errors", () => {
  it("reads the documented error shape", async () => {
    stubFetch(json(errorBody("invalid_credentials", "Sai mật khẩu"), 401));
    const error = await api.login("a", "b").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("invalid_credentials");
    expect((error as ApiError).message).toBe("Sai mật khẩu");
  });

  it("falls back to a generic message when the body is not JSON", async () => {
    stubFetch(new Response("<html>bad gateway</html>", { status: 502 }));
    const error = (await api.health().catch((e: unknown) => e)) as ApiError;
    expect(error.code).toBe("http_502");
    expect(error.kind).toBe("other");
  });

  it("signals unauthorized on 401 of an ordinary call", async () => {
    stubFetch(json(errorBody("not_authenticated", "Cần đăng nhập"), 401));
    await api.myTickets({}).catch(() => undefined);
    expect(signals).toEqual(["unauthorized"]);
  });

  it("does not signal on the 401 of login or of the who-am-I call", async () => {
    stubFetch(json(errorBody("invalid_credentials", "Sai"), 401));
    await api.login("a", "b").catch(() => undefined);
    await api.me().catch(() => undefined);
    expect(signals).toEqual([]);
  });

  it("signals password_change_required on its 403 and keeps the error kind", async () => {
    stubFetch(json(errorBody("password_change_required", "Hãy đổi mật khẩu"), 403));
    const error = (await api.myTickets({}).catch((e: unknown) => e)) as ApiError;
    expect(signals).toEqual(["password_change_required"]);
    expect(error.kind).toBe("password_change_required");
  });

  it("does not take every 403 for a password change", async () => {
    stubFetch(json(errorBody("staff_only", "Chỉ IT"), 403));
    const error = (await api.deskQueue({}).catch((e: unknown) => e)) as ApiError;
    expect(error.kind).toBe("forbidden");
    expect(signals).toEqual([]);
  });

  it("names a busy conversation and a rate limit in plain Vietnamese", async () => {
    stubFetch(json(errorBody("conversation_busy", "busy"), 409));
    const busy = await api.sendMessage("c", "x").catch((e: unknown) => e);
    expect((busy as ApiError).kind).toBe("conversation_busy");
    expect(describeError(busy)).toMatch(/thử lại sau ít giây/);

    stubFetch(json(errorBody("too_many_attempts", "Quá nhiều lần thử"), 429));
    const limited = await api.login("a", "b").catch((e: unknown) => e);
    expect((limited as ApiError).kind).toBe("rate_limited");
    expect(describeError(limited)).toBe("Quá nhiều lần thử");
  });

  it("describes a network failure without leaking the exception", () => {
    expect(describeError(new TypeError("Failed to fetch"))).toMatch(/Không kết nối/);
  });
});
