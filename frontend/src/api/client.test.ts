import { afterAll, afterEach, describe, expect, it, vi } from "vitest";
import { api } from "./endpoints";
import { ApiError, onApiSignal, type ApiSignal } from "./client";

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
  it.each([
    ["otp", () => api.submitOtp("c1", "123456")],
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

  it("encodes path parameters", async () => {
    const fetchMock = stubFetch(json({}));
    await api.myTicket("../x");
    expect(String(fetchMock.mock.calls[0]?.[0])).toBe("/api/tickets/..%2Fx");
  });
});

describe("api client errors", () => {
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
});
