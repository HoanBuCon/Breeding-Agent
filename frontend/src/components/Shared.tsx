import { ArrowLeft, Bot } from "lucide-react";
import { useId, useRef, type ReactNode } from "react";
import { Link } from "react-router-dom";
import type { TicketEvent } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatDateTime } from "@/lib/format";
import { useStickyScrollPadding } from "@/lib/stickyOffset";
import { describeEvent } from "@/lib/timeline";
import { cn } from "@/lib/utils";

interface PageShellProps {
  title?: string;
  wide?: boolean;
  /** A list page: exactly the height below the header, so the table scrolls inside and the pager stays on screen. */
  fill?: boolean;
  children: ReactNode;
}

/** A page without a title renders its own h1, as a detail page does in its summary header. */
export function PageShell({ title, wide, fill, children }: PageShellProps) {
  return (
    <div className={cn("mx-auto p-4", !wide && "max-w-7xl", fill && "flex h-(--page-height) flex-col")}>
      {title && <h1 className="mb-4 shrink-0 text-2xl font-semibold">{title}</h1>}
      {children}
    </div>
  );
}

interface DetailHeaderProps {
  number: string;
  subject: string;
  badges: ReactNode;
}

export function DetailHeader({ number, subject, badges }: DetailHeaderProps) {
  return (
    <header className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-2">
      <span className="text-xl font-semibold text-muted-foreground tabular-nums">{number}</span>
      <h1 className="min-w-0 text-xl font-semibold">{subject}</h1>
      <div className="flex flex-wrap items-center gap-2">{badges}</div>
    </header>
  );
}

export function FieldHeading({ children }: { children: ReactNode }) {
  return <h3 className="mb-1 font-semibold">{children}</h3>;
}

const AI_SUMMARY_LABEL = "Tóm tắt do AI tạo, chưa kiểm chứng";

const normalize = (text: string) => text.replace(/\s+/g, " ").trim();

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
    <section className="rounded-md border border-border bg-muted p-3" aria-label="Tóm tắt do AI">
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
    <ol aria-label="Dòng thời gian" className="flex flex-col gap-3">
      {events.map((event, index) => {
        const entry = describeEvent(event);
        return (
          <li key={`${event.created_at}-${index}`} className="flex flex-col gap-1">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <time dateTime={event.created_at} className="w-36 text-muted-foreground tabular-nums">
                {formatDateTime(event.created_at)}
              </time>
              <span className="font-medium">{entry.actor}</span>
              <span>{entry.sentence}</span>
              {entry.internal && <Badge>Nội bộ</Badge>}
            </div>
            {entry.notes.map((note) => (
              <p key={note.kind} className="rounded-md bg-muted px-3 py-2 whitespace-pre-wrap break-words sm:ml-39">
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

interface TicketHeaderProps {
  number: string;
  subject: string;
  back: { to: string; label: string };
  badges: ReactNode;
  /** `HeaderFact` items. */
  facts: ReactNode;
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

/**
 * The summary of a ticket at the top of its page (UI_DESIGN 6): it stays under the app header while the
 * page scrolls, except on a narrow screen where it would take too much of the view. The subject is cut
 * at two lines on screen; it is all there for a screen reader.
 */
export function TicketHeader({ number, subject, back, badges, facts, action }: TicketHeaderProps) {
  const header = useRef<HTMLElement>(null);
  useStickyScrollPadding(header);
  return (
    <header ref={header} className="z-10 -mx-4 mb-4 flex flex-col gap-2 border-b border-border bg-card px-4 py-3 md:sticky md:top-(--header-height)">
      <Button asChild variant="ghost" size="sm" className="self-start">
        <Link to={back.to}>
          <ArrowLeft className="size-4" aria-hidden />
          {back.label}
        </Link>
      </Button>
      <div className="flex flex-wrap items-baseline gap-x-3">
        <span className="text-xl font-semibold text-muted-foreground tabular-nums">{number}</span>
        <h1 className="line-clamp-2 min-w-0 text-xl font-semibold" title={subject}>
          {subject}
        </h1>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="flex flex-wrap items-center gap-2">{badges}</div>
        <dl className="flex flex-wrap gap-x-4 gap-y-1">{facts}</dl>
        {action && <div className="ml-auto flex flex-wrap items-center gap-2">{action}</div>}
      </div>
    </header>
  );
}

interface FieldControlProps {
  id: string;
  "aria-invalid": true | undefined;
  "aria-describedby": string | undefined;
}

interface FieldProps {
  label: string;
  /** Most fields are required, so only the optional ones are marked (UI_DESIGN 7.3). */
  optional?: boolean;
  /** What is wrong with the value, and how to fix it; shown right under the field. */
  error?: string | null;
  children: (control: FieldControlProps) => ReactNode;
}

/** A label above a control and the error under it, joined by `aria-invalid` and `aria-describedby`. */
export function Field({ label, optional, error, children }: FieldProps) {
  const id = useId();
  const errorId = `${id}-error`;
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="font-medium">
        {label}
        {optional && <span className="font-normal text-muted-foreground"> (tùy chọn)</span>}
      </label>
      {children({ id, "aria-invalid": error ? true : undefined, "aria-describedby": error ? errorId : undefined })}
      {error && (
        <p id={errorId} className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
