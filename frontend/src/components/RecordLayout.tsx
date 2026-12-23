import { Fragment, useRef, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { breadcrumbFor } from "@/lib/breadcrumb";
import { useStickyScrollPadding } from "@/lib/stickyOffset";

interface RecordHeaderProps {
  subject: string;
  badges: ReactNode;
  /** `HeaderFact` items. */
  facts?: ReactNode;
  /** The one primary action of the page, if there is a next step. */
  action?: ReactNode;
}

export function HeaderFact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline gap-1">
      <dt className="text-muted-foreground">{label}:</dt> <dd>{children}</dd>
    </div>
  );
}

/** The way back to the list (with its filters) and the number of the record, in one line. */
function Breadcrumb() {
  const { pathname, state } = useLocation();
  return (
    <nav aria-label="Đường dẫn">
      <ol className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
        {breadcrumbFor(pathname, state).map((crumb, index, all) => {
          const current = index === all.length - 1;
          return (
            <Fragment key={crumb.label}>
              {index > 0 && <li aria-hidden>/</li>}
              <li
                aria-current={current ? "page" : undefined}
                className={current ? "font-medium text-foreground tabular-nums" : undefined}
              >
                {crumb.to ? (
                  <Link to={crumb.to} className="link inline-flex min-h-6 items-center">
                    {crumb.label}
                  </Link>
                ) : (
                  crumb.label
                )}
              </li>
            </Fragment>
          );
        })}
      </ol>
    </nav>
  );
}

/**
 * The summary of a record at the top of its page (UI_DESIGN 5.2): it stays under the app header while
 * the page scrolls, except on a narrow screen where it would take too much of the view. The subject is
 * cut at two lines on screen; it is all there for a screen reader.
 */
export function RecordHeader({ subject, badges, facts, action }: RecordHeaderProps) {
  const header = useRef<HTMLElement>(null);
  useStickyScrollPadding(header);
  return (
    <header
      ref={header}
      className="z-10 flex flex-col gap-1 border-b border-border bg-background px-(--page-gutter) py-2 md:sticky md:top-(--header-height)"
    >
      <Breadcrumb />
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h1 className="line-clamp-2 min-w-0 flex-1 basis-80 text-lg font-semibold" title={subject}>
          {subject}
        </h1>
        {action && <div className="flex flex-wrap items-center gap-2">{action}</div>}
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-cell">
        {badges}
        {facts && <dl className="flex flex-wrap gap-x-4 gap-y-1">{facts}</dl>}
      </div>
    </header>
  );
}

interface RecordLayoutProps {
  header: ReactNode;
  panel: ReactNode;
  panelLabel: string;
  /** Long history: on a narrow screen it follows the panel, so the actions are not under all of it. */
  activity?: ReactNode;
  children: ReactNode;
}

const MAIN_COLUMN = "flex min-w-0 flex-col gap-4 px-(--page-gutter) py-4 lg:col-start-1";

/**
 * A record page: the header, then the work content next to a panel that runs to the bottom of the
 * window. The panel holds the actions and properties, so they are on screen without scrolling.
 */
export function RecordLayout({ header, panel, panelLabel, activity, children }: RecordLayoutProps) {
  return (
    <div className="flex min-h-(--page-height) flex-col">
      {header}
      <div className="grid flex-1 grid-cols-1 lg:grid-cols-[minmax(0,1fr)_22rem] lg:grid-rows-[auto_1fr]">
        <div className={MAIN_COLUMN}>{children}</div>
        <aside
          aria-label={panelLabel}
          className="border-t border-border chrome-panel lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:border-t-0 lg:border-l"
        >
          {panel}
        </aside>
        {activity && <div className={MAIN_COLUMN}>{activity}</div>}
      </div>
    </div>
  );
}

/** One block of the side panel; the blocks are told apart by a rule, not by boxes. */
export const PANEL_SECTION = "flex flex-col gap-2 border-b border-border px-(--page-gutter) py-3 last:border-b-0";

/** The properties of a record: names in one narrow column, values in the other. */
export function Facts({ children }: { children: ReactNode }) {
  return <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-cell">{children}</dl>;
}

export function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="break-words">{children}</dd>
    </>
  );
}

export function FieldHeading({ children }: { children: ReactNode }) {
  return <h2 className="mb-1 text-cell font-semibold text-secondary-foreground">{children}</h2>;
}
