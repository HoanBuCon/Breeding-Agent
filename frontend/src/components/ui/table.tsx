import type { HTMLAttributes, ReactNode, TdHTMLAttributes, ThHTMLAttributes } from "react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/utils";
import { Tooltip } from "./tooltip";

/**
 * The scroll area is a focusable region so a keyboard user can scroll a wide or long table. It takes
 * the height its list page leaves (`PageShell fill`) and no more. `relative` keeps the absolutely
 * positioned `sr-only` text of the rows inside it, or that text stretches the whole page; `busy` marks rows that are about to be replaced.
 */
export function Table({ className, label, busy, ...props }: HTMLAttributes<HTMLTableElement> & { label: string; busy?: boolean }) {
  return (
    <div
      role="region"
      aria-label={label}
      aria-busy={busy || undefined}
      tabIndex={0}
      className="relative min-h-40 overflow-auto rounded-md border border-border bg-card"
    >
      <table className={cn("w-full border-collapse text-left", className)} {...props} />
    </div>
  );
}

export function TableHead({ className, numeric, ...props }: ThHTMLAttributes<HTMLTableCellElement> & { numeric?: boolean }) {
  return (
    <th
      scope="col"
      className={cn(
        "sticky top-0 z-10 h-9 border-b border-border bg-muted px-3 text-xs font-medium text-muted-foreground",
        numeric ? "text-right" : "text-left",
        className,
      )}
      {...props}
    />
  );
}

export function TableRow({ className, ...props }: HTMLAttributes<HTMLTableRowElement>) {
  return <tr className={cn("h-(--row-height) border-b border-border last:border-b-0 hover:bg-accent", className)} {...props} />;
}

interface TableCellProps extends TdHTMLAttributes<HTMLTableCellElement> {
  numeric?: boolean;
}

export function TableCell({ className, numeric, ...props }: TableCellProps) {
  return (
    <td
      className={cn("px-3 text-cell", numeric ? "text-right tabular-nums" : "text-left", className)}
      {...props}
    />
  );
}

export function TruncatedText({ text, className }: { text: string; className?: string }) {
  return (
    <Tooltip content={text}>
      <span className={cn("block truncate", className)}>{text}</span>
    </Tooltip>
  );
}

/** The one link of a row. Its tooltip opens on focus too, so the full title is reachable by keyboard. */
export function RowLink({ to, fullText, children }: { to: string; fullText: string; children: ReactNode }) {
  return (
    <Tooltip content={fullText}>
      <Link to={to} className="text-primary hover:underline">
        {children}
      </Link>
    </Tooltip>
  );
}
