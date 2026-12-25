import { MessagesSquare } from "lucide-react";
import type { DeskTicket } from "@/api/types";
import { FieldHeading } from "@/components/RecordLayout";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { ScrollArea } from "@/components/ui/scroll-area";
import { formatDateTime } from "@/lib/format";
import { additionsOf, AI_SUMMARY_KIND } from "@/lib/timeline";

const MESSAGE = "rounded-md bg-muted px-3 py-2 whitespace-pre-wrap";

/** The description stays as it was filed, so where things stand now is read right after it; every word is one click away. */
export function RequesterWords({ ticket }: { ticket: DeskTicket }) {
  const additions = additionsOf(ticket.events);
  const latest = additions.at(-1);
  const summary = additions.filter((addition) => addition.summary).at(-1)?.summary;
  const count = ticket.requester_messages.length + additions.length;
  if (count === 0) return null;
  return (
    <section aria-label="Lời người yêu cầu" className="flex max-w-3xl flex-col items-start gap-3">
      {latest && (
        <div>
          <FieldHeading>Bổ sung mới nhất từ người yêu cầu ({additions.length} lần)</FieldHeading>
          <p className="whitespace-pre-wrap">
            <time dateTime={latest.at} className="mr-3 text-muted-foreground tabular-nums">
              {formatDateTime(latest.at)}
            </time>
            {latest.words}
          </p>
          {summary && (
            <p className="mt-2 whitespace-pre-wrap">
              <span className="text-muted-foreground">{AI_SUMMARY_KIND}: </span>
              {summary}
            </p>
          )}
        </div>
      )}
      <Dialog>
        <DialogTrigger asChild>
          <Button variant="secondary">
            <MessagesSquare className="size-4" aria-hidden />
            Đọc lời người yêu cầu ({count})
          </Button>
        </DialogTrigger>
        <DialogContent className="max-w-2xl">
          <DialogTitle>Lời người yêu cầu (nguyên văn)</DialogTitle>
          <DialogDescription>
            Tin nhắn dẫn tới ticket này và những gì họ bổ sung sau đó. Không gồm câu trả lời của Agent 67.
          </DialogDescription>
          <ScrollArea
            size="sm"
            className="flex max-h-[65dvh] flex-col gap-4"
            tabIndex={0}
            aria-label="Tin nhắn của người yêu cầu"
          >
            {ticket.requester_messages.length > 0 && (
              <div>
                <FieldHeading>Trước khi tạo ticket</FieldHeading>
                <ul className="flex flex-col gap-2">
                  {ticket.requester_messages.map((message, index) => (
                    <li key={index} className={MESSAGE}>
                      {message}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {additions.length > 0 && (
              <div>
                <FieldHeading>Bổ sung sau khi tạo ticket</FieldHeading>
                <ul className="flex flex-col gap-2">
                  {additions.map(({ words, at }, index) => (
                    <li key={index} className={MESSAGE}>
                      <time dateTime={at} className="block text-sm text-muted-foreground tabular-nums">
                        {formatDateTime(at)}
                      </time>
                      {words}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </ScrollArea>
        </DialogContent>
      </Dialog>
    </section>
  );
}
