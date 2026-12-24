import { ROUTES } from "@/lib/routes";
/** Link allowlist for text the agent wrote (NFR-SEC-07): in-app routes only. */

const INTERNAL_ROUTES = [ROUTES.chat, ROUTES.tickets, ROUTES.approvals, ROUTES.desk];
const PROBE_ORIGIN = "http://allowlist.invalid";
// Whitespace, control characters and backslashes make browsers read a path differently
// from the way this check does.
// eslint-disable-next-line no-control-regex
const UNSAFE_CHARACTER = /[\s\u0000-\u001f\u007f\\]/;

export function isAllowedLink(href: string | undefined): href is string {
  if (!href || UNSAFE_CHARACTER.test(href)) return false;
  if (!href.startsWith("/") || href.startsWith("//")) return false;
  let parsed: URL;
  try {
    parsed = new URL(href, PROBE_ORIGIN);
  } catch {
    return false;
  }
  if (parsed.origin !== PROBE_ORIGIN) return false;
  return INTERNAL_ROUTES.some((route) => parsed.pathname === route || parsed.pathname.startsWith(`${route}/`));
}

/** An address of another system, given by the server: followed only when it is a web page. */
export function webAddress(href: string | null | undefined): string | undefined {
  if (!href) return undefined;
  try {
    return ["http:", "https:"].includes(new URL(href).protocol) ? href : undefined;
  } catch {
    return undefined;
  }
}
