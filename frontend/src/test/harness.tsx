import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { vi } from "vitest";
import { StrictMode, useEffect } from "react";
import {
  createMemoryRouter,
  RouterProvider,
  useLocation,
  useNavigate,
  type Location,
  type NavigateFunction,
  type To,
} from "react-router-dom";
import { App } from "@/app/App";
import { ThemeProvider } from "@/components/ThemeProvider";
import { SessionWatcher } from "@/features/auth/session";
import type { User } from "@/api/types";

export const staff: User = {
  employee_code: "NV0100",
  full_name: "Nhân viên IT",
  title: "Kỹ thuật viên",
  department_code: "IT",
  department_name: "Phòng IT",
  role: "it_agent",
  is_it_staff: true,
  must_change_password: false,
  pending_approvals: 0,
  department_pending: null,
  owns_resources: false,
  can_manage_people: false,
  ticket_desk: "core",
};

export const employee: User = {
  ...staff,
  employee_code: "NV0001",
  full_name: "Nhân viên thường",
  role: "employee",
  is_it_staff: false,
  department_code: "KD",
  department_name: "Kinh doanh",
};

export type Handler = (request: {
  body: unknown;
  url: URL;
  headers: Headers;
}) => Response | unknown | Promise<Response | unknown>;

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

export function apiError(status: number, code: string, message: string): Response {
  return json({ error: { code, message } }, status);
}

export interface CallLog {
  method: string;
  path: string;
  body: unknown;
}

/** A fake backend: keys look like "GET /api/auth/me". Unlisted calls answer 404. */
export function mockBackend(handlers: Record<string, Handler>) {
  const calls: CallLog[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    const text = typeof init?.body === "string" ? init.body : undefined;
    const body = text ? (JSON.parse(text) as unknown) : undefined;
    calls.push({ method, path: url.pathname, body });
    const handler = handlers[`${method} ${url.pathname}`];
    if (!handler) return apiError(404, "not_found", "Không tìm thấy");
    const result = await handler({ body, url, headers: new Headers(init?.headers) });
    return result instanceof Response ? result : json(result);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

/** An event stream that stays open and says nothing. */
export const NEVER_ENDING: Handler = () => new Response(new ReadableStream(), { status: 200 });

/** A handler that keeps the address of every request it answers. */
export function recordQueries(body: (url: URL) => unknown) {
  const seen: URL[] = [];
  const handler: Handler = ({ url }) => {
    seen.push(url);
    return body(url);
  };
  return { seen, handler, last: () => seen[seen.length - 1]! };
}

/** An event stream the test can write to. */
export function controlledStream() {
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({ start: (c) => (controller = c) });
  return {
    response: () => new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } }),
    send: (text: string) => controller.enqueue(encoder.encode(text)),
  };
}

/** Where the app under test is now, and a way to move it as the browser buttons would. */
export const router = {} as { location: Location; navigate: NavigateFunction };

function RouterProbe() {
  const location = useLocation();
  const navigate = useNavigate();
  useEffect(() => {
    Object.assign(router, { location, navigate });
  }, [location, navigate]);
  return null;
}

export function renderApp(entry: string | (Exclude<To, string> & { state?: unknown }), { strict = false } = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const memory = createMemoryRouter(
    [
      {
        path: "*",
        element: (
          <>
            <SessionWatcher>
              <App />
            </SessionWatcher>
            <RouterProbe />
          </>
        ),
      },
    ],
    { initialEntries: [entry] },
  );
  const app = (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={memory} />
      </QueryClientProvider>
    </ThemeProvider>
  );
  return render(strict ? <StrictMode>{app}</StrictMode> : app);
}
