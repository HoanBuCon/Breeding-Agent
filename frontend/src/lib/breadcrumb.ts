import { ROUTES } from "@/lib/routes";
export interface Crumb {
  label: string;
  to?: string;
}

/** Pages one level down: those of the IT portal that are not a ticket number, and the demo pages. */
const SUBPAGES: Record<string, Record<string, string>> = {
  desk: {
    audit: "Nhật ký kiểm toán",
    "locked-accounts": "Tài khoản bị khóa",
    trace: "Trace hội thoại",
    sync: "Đồng bộ",
  },
  demo: { documents: "Tài liệu nội bộ", rights: "Cây phân quyền" },
};

/** A conversation id is too long for the one-line bar on a phone; the page shows it itself. */
const DESK_CHILD_LABEL = "Chi tiết";

const SECTIONS: Record<string, { label: string; to: string }> = {
  desk: { label: "Hàng đợi", to: ROUTES.desk },
  tickets: { label: "Ticket", to: ROUTES.tickets },
  approvals: { label: "Phê duyệt", to: ROUTES.approvals },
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
  const subpage = section && id ? SUBPAGES[section]?.[id] : undefined;
  if (subpage && child) {
    const list = `/${section}/${id}`;
    const listAddress = listReturnFrom(state, list) ?? list;
    return [
      { label: subpage, to: listAddress },
      { label: section === "desk" ? DESK_CHILD_LABEL : decodePathSegment(child) },
    ];
  }
  if (subpage) return [{ label: subpage }];
  const known = section ? SECTIONS[section] : undefined;
  if (!known) return [];
  if (!id) return [{ label: known.label }];
  const listAddress = listReturnFrom(state, known.to) ?? known.to;
  return [{ label: known.label, to: listAddress }, { label: decodePathSegment(id) }];
}
