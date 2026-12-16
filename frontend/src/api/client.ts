/** The only place that talks HTTP to the backend (HO-007 section 6). */

export const API_PREFIX = "/api";
export const CSRF_HEADER = "X-Requested-With";
export const CSRF_VALUE = "helpdesk-web";

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

export type ApiErrorKind =
  | "unauthorized"
  | "password_change_required"
  | "conversation_busy"
  | "rate_limited"
  | "forbidden"
  | "not_found"
  | "other";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }

  get kind(): ApiErrorKind {
    if (this.status === 401) return "unauthorized";
    if (this.status === 403 && this.code === "password_change_required") {
      return "password_change_required";
    }
    if (this.status === 409 && this.code === "conversation_busy") return "conversation_busy";
    if (this.status === 429) return "rate_limited";
    if (this.status === 403) return "forbidden";
    if (this.status === 404) return "not_found";
    return "other";
  }
}

export type ApiSignal = "unauthorized" | "password_change_required";
type SignalListener = (signal: ApiSignal) => void;

const listeners = new Set<SignalListener>();

/** The session layer listens here, so a 401 or a forced password change anywhere reaches it. */
export function onApiSignal(listener: SignalListener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export type Query = Record<string, string | number | boolean | readonly string[] | undefined>;

export interface RequestOptions {
  body?: unknown;
  query?: Query;
  /** Calls where 401 is an ordinary answer (who am I, wrong password) do not raise the signal. */
  expectUnauthorized?: boolean;
  signal?: AbortSignal;
}

export function buildUrl(path: string, query?: Query): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === undefined) continue;
    if (typeof value === "object") value.forEach((item) => params.append(key, item));
    else params.append(key, String(value));
  }
  const text = params.toString();
  return `${API_PREFIX}${path}${text ? `?${text}` : ""}`;
}

export function requestHeaders(method: string, hasBody: boolean): Record<string, string> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (hasBody) headers["Content-Type"] = "application/json";
  if (!SAFE_METHODS.has(method.toUpperCase())) headers[CSRF_HEADER] = CSRF_VALUE;
  return headers;
}

async function readError(response: Response): Promise<ApiError> {
  let code = `http_${response.status}`;
  let message = `Yêu cầu không thành công (mã ${response.status}).`;
  try {
    const data: unknown = await response.json();
    const error = (data as { error?: { code?: unknown; message?: unknown } } | null)?.error;
    if (typeof error?.code === "string") code = error.code;
    if (typeof error?.message === "string") message = error.message;
  } catch {
    // A body that is not the documented error shape keeps the fallback above.
  }
  return new ApiError(response.status, code, message);
}

export async function request<T>(
  method: string,
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const hasBody = options.body !== undefined;
  const response = await fetch(buildUrl(path, options.query), {
    method,
    credentials: "include",
    headers: requestHeaders(method, hasBody),
    body: hasBody ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
  });
  if (!response.ok) {
    const error = await readError(response);
    if (error.kind === "password_change_required") {
      listeners.forEach((listener) => listener("password_change_required"));
    } else if (error.kind === "unauthorized" && !options.expectUnauthorized) {
      listeners.forEach((listener) => listener("unauthorized"));
    }
    throw error;
  }
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    switch (error.kind) {
      case "conversation_busy":
        return "Hội thoại đang được xử lý ở nơi khác. Hãy thử lại sau ít giây.";
      case "rate_limited":
        return error.message || "Bạn thao tác quá nhanh hoặc đã vượt hạn mức. Hãy thử lại sau.";
      default:
        return error.message;
    }
  }
  return "Không kết nối được máy chủ. Hãy kiểm tra mạng rồi thử lại.";
}
