import type { ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import type { ListReturnState } from "@/lib/breadcrumb";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";

/** The phone form of a table: one ruled entry per record, so nothing has to scroll sideways. */
export function RowList({ label, busy, children }: { label: string; busy?: boolean; children: ReactNode }) {
  return (
    <ScrollArea
      as="ul"
      aria-label={label}
      aria-busy={busy || undefined}
      className="relative flex min-h-0 flex-col border-t border-border"
    >
      {children}
    </ScrollArea>
  );
}

export const ROW_ENTRY = "flex flex-col gap-1 border-b border-border px-(--page-gutter) py-2";

/** An entry that opens a record; the list it was in travels with the link, as from a table row. */
export function RowLinkEntry({ to, className, children }: { to: string; className?: string; children: ReactNode }) {
  const { pathname, search } = useLocation();
  const state: ListReturnState = { from: pathname + search };
  return (
    <li>
      <Link to={to} state={state} className={cn(ROW_ENTRY, "hover:bg-accent", className)}>
        {children}
      </Link>
    </li>
  );
}
