import type { TicketEvent } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/format";
import { describeEvent } from "@/lib/timeline";

export function EventList({ events }: { events: readonly TicketEvent[] }) {
  if (events.length === 0) return <p className="text-muted-foreground">Chưa có sự kiện.</p>;
  return (
    <ol aria-label="Dòng thời gian" className="flex flex-col gap-2">
      {events.map((event, index) => {
        const entry = describeEvent(event);
        const at = entry.writtenAt ?? event.created_at;
        return (
          <li
            key={`${event.created_at}-${index}`}
            className="grid grid-cols-1 gap-x-3 gap-y-1 sm:grid-cols-[auto_minmax(0,1fr)]"
          >
            <time dateTime={at} className="w-36 text-muted-foreground tabular-nums max-sm:text-xs">
              {formatDateTime(at)}
            </time>
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span className="font-medium">{entry.actor}</span>
              <span>{entry.sentence}</span>
              {entry.internal && <Badge>Nội bộ</Badge>}
            </div>
            {entry.notes.map((note) => (
              <p
                key={note.kind}
                className="max-w-3xl text-secondary-foreground whitespace-pre-wrap break-words sm:col-start-2"
              >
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
