import { Bot } from "lucide-react";
import { memo } from "react";
import type { Citation } from "@/api/types";
import { SafeMarkdown } from "@/components/SafeMarkdown";
import { cn } from "@/lib/utils";

interface BubbleProps {
  role: string;
  content: string;
  citations?: readonly Citation[];
  /** Ticket numbers in the answer become links; only a signed-in reader can open a ticket page. */
  linkTickets?: boolean;
}

const NO_CITATIONS: readonly Citation[] = [];

/** Memoized: a progress label or a new notice must not re-render every message of the log. */
export const Bubble = memo(function Bubble({ role, content, citations = NO_CITATIONS, linkTickets }: BubbleProps) {
  const mine = role === "user";
  return (
    <div className={cn("flex", mine ? "justify-end" : "justify-start")}>
      <div
        data-message={role}
        className={cn("min-h-10", mine ? "max-w-lg rounded-md bg-muted px-3 py-2" : "w-full min-w-0")}
      >
        {role === "assistant" ? (
          <>
            <p className="flex items-center gap-1 text-xs font-semibold text-secondary-foreground">
              <Bot className="size-3.5" aria-hidden /> Trợ lý AI
            </p>
            <SafeMarkdown text={content} citations={citations} linkTickets={linkTickets} />
            <Sources citations={citations} />
          </>
        ) : (
          <p className="whitespace-pre-wrap break-words">{content}</p>
        )}
      </div>
    </div>
  );
});

function Sources({ citations }: { citations: readonly Citation[] }) {
  if (citations.length === 0) return null;
  return (
    <section aria-label="Nguồn trích dẫn" className="mt-2 border-t border-border pt-2">
      <h3 className="mb-1 text-xs font-semibold text-muted-foreground">Nguồn</h3>
      <ul className="flex flex-col gap-1">
        {citations.map((citation) => (
          <li key={citation.ref} className="flex flex-wrap items-baseline gap-x-2 text-xs">
            <span className="text-muted-foreground tabular-nums">
              {citation.document_code} · mục {citation.ord}
            </span>
            <span className="font-medium">{citation.document_title}</span>
            {citation.heading && <span className="text-muted-foreground">{citation.heading}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}
