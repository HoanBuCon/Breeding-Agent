import { Bot } from "lucide-react";
import type { ReactNode } from "react";
import type { TicketEvent } from "@/api/types";
import { describeEventPayload, eventLabel, formatDateTime } from "@/lib/format";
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
    <ol className="flex flex-col gap-2">
      {events.map((event, index) => (
        <li key={index} className="flex flex-wrap gap-x-3">
          <span className="w-36 text-muted-foreground tabular-nums">{formatDateTime(event.created_at)}</span>
          <span className="font-medium">{eventLabel(event.event_type)}</span>
          <span className="text-muted-foreground">{describeEventPayload(event.payload)}</span>
        </li>
      ))}
    </ol>
  );
}
