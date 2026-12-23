import { Bot } from "lucide-react";
import { FieldHeading } from "@/components/RecordLayout";
import { ScrollArea } from "@/components/ui/scroll-area";

const AI_SUMMARY_LABEL = "Tóm tắt do AI tạo, chưa kiểm chứng";

const normalize = (text: string) => text.replace(/\s+/g, " ").trim();

/** What the person typed in the chat, as plain text, next to what the agent wrote about it. */
export function RequesterMessages({ messages }: { messages: readonly string[] }) {
  if (messages.length === 0) return null;
  return (
    <section aria-label="Lời người yêu cầu">
      <FieldHeading>Lời người yêu cầu trong hội thoại (nguyên văn)</FieldHeading>
      <ScrollArea
        as="ul"
        size="sm"
        className="flex max-h-80 flex-col gap-2"
        tabIndex={0}
        aria-label="Tin nhắn của người yêu cầu"
      >
        {messages.map((message, index) => (
          <li key={index} className="rounded-md bg-muted px-3 py-2 whitespace-pre-wrap break-words">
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
