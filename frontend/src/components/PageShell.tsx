import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

interface PageShellProps {
  /** A list page: exactly the height below the header, so the table scrolls inside and the pager stays on screen. */
  fill?: boolean;
  /** With `fill`, on a narrow screen the page is as tall as its content and scrolls, instead of squeezing a long block into the screen height. */
  growOnNarrow?: boolean;
  children: ReactNode;
}

export function PageShell({ fill, growOnNarrow, children }: PageShellProps) {
  return (
    <div
      className={cn(
        fill && "flex h-(--page-height) flex-col",
        fill && growOnNarrow && "max-md:h-auto max-md:min-h-(--page-height)",
      )}
    >
      {children}
    </div>
  );
}

interface PageHeaderProps {
  title: string;
  /** One sentence on what the page is for, where the title does not say it. */
  description?: string;
  /** What acts on the page as a whole, at the right end of the title row. */
  actions?: ReactNode;
  /** The filters of the list below. */
  children?: ReactNode;
}

/** The top of every page: title and page actions, then the filters, all on the same left edge as the content. */
export function PageHeader({ title, description, actions, children }: PageHeaderProps) {
  return (
    <div className="flex shrink-0 flex-col gap-2 px-(--page-gutter) py-2">
      <div className="flex min-h-8 flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h1 className="text-lg font-semibold">{title}</h1>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {description && <p className="max-w-3xl text-cell text-muted-foreground">{description}</p>}
      {children}
    </div>
  );
}
