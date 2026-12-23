import { Bot, SlidersHorizontal } from "lucide-react";
import { Fragment, useId, useRef, useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import type { TicketEvent } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { breadcrumbFor } from "@/lib/breadcrumb";
import { formatDateTime } from "@/lib/format";
import { useStickyScrollPadding } from "@/lib/stickyOffset";
import { describeEvent } from "@/lib/timeline";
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
    <div className={cn(fill && "flex h-(--page-height) flex-col", fill && growOnNarrow && "max-md:h-auto max-md:min-h-(--page-height)")}>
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

/** The filters of a list: in a row on a wide screen, behind one button on a phone. */
export function FilterPanel({ active, children }: { /** How many filters are in force. */ active: number; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div className="flex flex-col items-start gap-2">
      <Button variant="outline" size="sm" className="md:hidden" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <SlidersHorizontal className="size-4" aria-hidden /> Bộ lọc{active > 0 && ` (${active})`}
      </Button>
      <div id={id} className={cn("w-full flex-wrap items-center gap-x-4 gap-y-2 text-cell md:flex", open ? "flex" : "hidden")}>
        {children}
      </div>
    </div>
  );
}

export function FieldHeading({ children }: { children: ReactNode }) {
  return <h2 className="mb-1 text-cell font-semibold text-secondary-foreground">{children}</h2>;
}

const AI_SUMMARY_LABEL = "Tóm tắt do AI tạo, chưa kiểm chứng";

const normalize = (text: string) => text.replace(/\s+/g, " ").trim();

/** What the person typed in the chat, as plain text, next to what the agent wrote about it. */
export function RequesterMessages({ messages }: { messages: readonly string[] }) {
  if (messages.length === 0) return null;
  return (
    <section aria-label="Lời người yêu cầu">
      <FieldHeading>Lời người yêu cầu trong hội thoại (nguyên văn)</FieldHeading>
      <ScrollArea as="ul" size="sm" className="flex max-h-80 flex-col gap-2" tabIndex={0} aria-label="Tin nhắn của người yêu cầu">
        {messages.map((message, index) => (
          <li key={index} className="border-l-2 border-border-strong pl-3 whitespace-pre-wrap break-words">
            {message}
          </li>
        ))}
      </ScrollArea>
    </section>
  );
}

interface AiSummaryProps {
  text: string | null | undefined;
  label?: string;
  /** The summary is hidden when it only repeats this text. */
  unlessSameAs?: string | null;
}

/** Text the agent wrote about a person's claim, shown as plain text under a fixed label (FR-AGT-12). */
export function AiSummary({ text, label, unlessSameAs }: AiSummaryProps) {
  if (!text) return null;
  if (unlessSameAs && normalize(unlessSameAs) === normalize(text)) return null;
  return (
    <section className="rounded-md bg-muted px-3 py-2" aria-label="Tóm tắt do AI">
      <p className="mb-1 flex items-center gap-2 text-sm font-semibold text-secondary-foreground">
        <Bot className="size-4" aria-hidden />
        {label || AI_SUMMARY_LABEL}
      </p>
      <p className="whitespace-pre-wrap">{text}</p>
    </section>
  );
}

export function EventList({ events }: { events: readonly TicketEvent[] }) {
  if (events.length === 0) return <p className="text-muted-foreground">Chưa có sự kiện.</p>;
  return (
    <ol aria-label="Dòng thời gian" className="flex flex-col gap-2">
      {events.map((event, index) => {
        const entry = describeEvent(event);
        return (
          <li key={`${event.created_at}-${index}`} className="grid grid-cols-1 gap-x-3 gap-y-1 sm:grid-cols-[auto_minmax(0,1fr)]">
            <time dateTime={event.created_at} className="w-36 text-muted-foreground tabular-nums max-sm:text-xs">
              {formatDateTime(event.created_at)}
            </time>
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span className="font-medium">{entry.actor}</span>
              <span>{entry.sentence}</span>
              {entry.internal && <Badge>Nội bộ</Badge>}
            </div>
            {entry.notes.map((note) => (
              <p key={note.kind} className="max-w-3xl border-l-2 border-border pl-3 text-secondary-foreground whitespace-pre-wrap break-words sm:col-start-2">
                <span className="font-medium">{note.kind}: </span>
                {note.text}
              </p>
            ))}
          </li>
        );
      })}
    </ol>
  );
}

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
              <li aria-current={current ? "page" : undefined} className={current ? "font-medium text-foreground tabular-nums" : undefined}>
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
    <header ref={header} className="z-10 flex flex-col gap-1 border-b border-border bg-background px-(--page-gutter) py-2 md:sticky md:top-(--header-height)">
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
        <aside aria-label={panelLabel} className="border-t border-border bg-chrome lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:border-t-0 lg:border-l">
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
