import { ArrowDown, ArrowUp } from "lucide-react";
import type { HTMLAttributes, MouseEvent, ReactNode, TdHTMLAttributes, ThHTMLAttributes } from "react";
import { Link, useLocation } from "react-router-dom";
import type { ListReturnState } from "@/lib/breadcrumb";
import type { SortOrder } from "@/lib/sort";
import { cn } from "@/lib/utils";
import { ScrollArea } from "./scroll-area";
import { Tooltip } from "./tooltip";

// The last column ends on the page margin, so a vertical scrollbar takes its width out of that margin.
function followScrollbarWidth(area: HTMLDivElement | null) {
  if (!area || typeof ResizeObserver === "undefined") return;
  const observer = new ResizeObserver(() =>
    area.style.setProperty("--scrollbar-taken", `${area.offsetWidth - area.clientWidth}px`),
  );
  observer.observe(area);
  return () => observer.disconnect();
}

/**
 * The scroll area is a focusable region so a keyboard user can scroll a wide or long table. It takes
 * the height its list page leaves (`PageShell fill`) and no more. `relative` keeps the absolutely
 * positioned `sr-only` text of the rows inside it, or that text stretches the whole page; `busy` marks rows that are about to be replaced.
 */
export function Table({
  className,
  label,
  busy,
  ...props
}: HTMLAttributes<HTMLTableElement> & { label: string; busy?: boolean }) {
  return (
    <ScrollArea
      ref={followScrollbarWidth}
      orientation="both"
      role="region"
      aria-label={label}
      aria-busy={busy || undefined}
      tabIndex={0}
      className="table-end relative min-h-40 border-t border-border bg-card"
    >
      <table
        className={cn(
          "w-full border-collapse text-left [&_td:first-child]:pl-(--page-gutter) [&_td:last-child]:pr-(--table-end-gutter) [&_th:first-child]:pl-(--page-gutter) [&_th:last-child]:pr-(--table-end-gutter)",
          className,
        )}
        {...props}
      />
    </ScrollArea>
  );
}

export function TableHead({
  className,
  numeric,
  ...props
}: ThHTMLAttributes<HTMLTableCellElement> & { numeric?: boolean }) {
  return (
    <th
      scope="col"
      className={cn(
        "sticky top-0 z-10 h-8 border-b border-border bg-chrome px-3 text-xs font-medium whitespace-nowrap text-muted-foreground",
        numeric ? "text-right" : "text-left",
        className,
      )}
      {...props}
    />
  );
}

interface SortableTableHeadProps {
  /** Null when the table is not sorted by this column. */
  direction: SortOrder | null;
  onSort: () => void;
  numeric?: boolean;
  children: ReactNode;
}

const ARIA_SORT = { asc: "ascending", desc: "descending" } as const;

/** The title of a column that can be sorted: a button in the cell, and an arrow only on the column in use. */
export function SortableTableHead({ direction, onSort, numeric, children }: SortableTableHeadProps) {
  const Arrow = direction === "desc" ? ArrowDown : ArrowUp;
  return (
    <TableHead numeric={numeric} aria-sort={direction ? ARIA_SORT[direction] : undefined}>
      <button
        type="button"
        onClick={onSort}
        className="-mx-1 inline-flex min-h-7 items-center gap-1 rounded-sm px-1 hover:text-foreground"
      >
        {children}
        {direction && <Arrow className="size-4" aria-hidden />}
      </button>
    </TableHead>
  );
}

/** A double click anywhere on a row follows its `RowLink`, unless it was meant for a control of the row. */
function openRow(event: MouseEvent<HTMLTableRowElement>) {
  if (event.target instanceof Element && event.target.closest("a, button, input, select, label")) return;
  const link = event.currentTarget.querySelector<HTMLAnchorElement>("a[data-row-link]");
  if (!link) return;
  window.getSelection()?.removeAllRanges(); // the word the double click has just selected
  link.click();
}

export function TableRow({ className, ...props }: HTMLAttributes<HTMLTableRowElement>) {
  return (
    <tr
      className={cn("h-(--row-height) border-b border-border hover:bg-accent", className)}
      onDoubleClick={openRow}
      {...props}
    />
  );
}

interface TableCellProps extends TdHTMLAttributes<HTMLTableCellElement> {
  numeric?: boolean;
}

export function TableCell({ className, numeric, ...props }: TableCellProps) {
  return (
    <td className={cn("px-3 text-cell", numeric ? "text-right tabular-nums" : "text-left", className)} {...props} />
  );
}

export function TruncatedText({ text, className }: { text: string; className?: string }) {
  return (
    <Tooltip content={text}>
      <span className={cn("block truncate", className)}>{text}</span>
    </Tooltip>
  );
}

/**
 * The one link of a row. Its tooltip opens on focus too, so the full title is reachable by keyboard.
 * The list it was in travels with the link, so the detail page can lead back to the same filters.
 */
export function RowLink({ to, fullText, children }: { to: string; fullText: string; children: ReactNode }) {
  const { pathname, search } = useLocation();
  const state: ListReturnState = { from: pathname + search };
  return (
    <Tooltip content={fullText}>
      <Link to={to} state={state} data-row-link className="font-medium hover:underline">
        {children}
      </Link>
    </Tooltip>
  );
}
