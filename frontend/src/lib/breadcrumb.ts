export interface Crumb {
  label: string;
  to?: string;
}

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

/** The trail for a path; chat and account pages have none because they are single screens. */
export function breadcrumbFor(pathname: string): Crumb[] {
  const [section, id] = pathname.split("/").filter(Boolean);
  const known = section ? SECTIONS[section] : undefined;
  if (!known) return [];
  const root: Crumb[] = known.root ? [{ label: known.root }] : [];
  if (!id) return [...root, { label: known.label }];
  return [...root, { label: known.label, to: known.to }, { label: decodePathSegment(id) }];
}
