export interface Crumb {
  label: string;
  to?: string;
}

/** Pages under the IT portal that are not a ticket number. */
const DESK_PAGES: Record<string, string> = { audit: "Nhật ký kiểm toán", "security-holds": "Tài khoản bị giữ", trace: "Trace hội thoại" };

/** A conversation id is too long for the one-line bar on a phone; the page shows it itself. */
const DESK_CHILD_LABEL = "Chi tiết";

const SECTIONS: Record<string, { label: string; to: string; root?: string }> = {
  desk: { label: "Hàng đợi", to: "/desk", root: "Cổng IT" },
  tickets: { label: "Ticket của tôi", to: "/tickets" },
  approvals: { label: "Phê duyệt", to: "/approvals" },
};

/** A malformed escape such as %E0%A4%A makes decodeURIComponent throw; the raw text is shown instead. */
function decodePathSegment(segment: string): string {
  try {
    return decodeURIComponent(segment);
  } catch {
    return segment;
  }
}

/** What a list puts in the router state of the links to its rows, so the detail page can lead back to the same filters, page and order. */
export interface ListReturnState {
  from: string;
}

/**
 * The address to return to, taken from router state only when it is the list itself (the path, with or
 * without a query). State comes from history, so anything else is dropped rather than followed.
 */
export function listReturnFrom(state: unknown, listPath: string): string | undefined {
  const from = (state as Partial<ListReturnState> | null)?.from;
  if (typeof from !== "string") return undefined;
  return from === listPath || from.startsWith(`${listPath}?`) ? from : undefined;
}

/** The trail for a path; chat and account pages have none because they are single screens. `state` is the router state of the page, for the way back to the list. */
export function breadcrumbFor(pathname: string, state?: unknown): Crumb[] {
  const [section, id, child] = pathname.split("/").filter(Boolean);
  const deskPage = section === "desk" && id ? DESK_PAGES[id] : undefined;
  if (deskPage && child) {
    const list = `/desk/${id}`;
    const listAddress = listReturnFrom(state, list) ?? list;
    return [{ label: "Cổng IT" }, { label: deskPage, to: listAddress }, { label: DESK_CHILD_LABEL }];
  }
  if (deskPage) return [{ label: "Cổng IT" }, { label: deskPage }];
  const known = section ? SECTIONS[section] : undefined;
  if (!known) return [];
  const root: Crumb[] = known.root ? [{ label: known.root }] : [];
  if (!id) return [...root, { label: known.label }];
  const listAddress = listReturnFrom(state, known.to) ?? known.to;
  return [...root, { label: known.label, to: listAddress }, { label: decodePathSegment(id) }];
}
