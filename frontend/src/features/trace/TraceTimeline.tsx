import { Bell, Bot, Cpu, EyeOff, User, Wrench } from "lucide-react";
import type { ReactNode } from "react";
import type { TraceEventItem, TraceItem, TraceLlmItem, TraceMessageItem, TraceToolItem } from "@/api/types";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/format";
import { decisionLabel, decisionTone, eventLabel, formatCost, formatCount, purposeLabel } from "./labels";

const HIDDEN_NOTE = "Nội dung bị ẩn vì có thể lặp lại tài liệu bạn không có quyền đọc.";
const PARTLY_HIDDEN_NOTE = "Một phần bị ẩn vì thuộc tài liệu bạn không có quyền đọc.";

/** Stored JSON and typed text are only ever shown as text, never as markup. */
const asText = (value: unknown) => JSON.stringify(value, null, 2);

/** One row of the timeline: time, kind, what happened, and its cost in a column of its own so numbers line up. */
function ItemFrame({
  icon,
  title,
  at,
  metrics,
  children,
}: {
  icon: ReactNode;
  title: ReactNode;
  at: string;
  metrics?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <li className="border-b border-border last:border-b-0">
      <div className="flex flex-wrap items-start gap-x-3 gap-y-1 py-2 md:flex-nowrap">
        <time dateTime={at} className="w-32 shrink-0 text-xs text-muted-foreground tabular-nums">
          {formatDateTime(at)}
        </time>
        <span className="flex h-5 shrink-0 items-center">{icon}</span>
        <div className="flex min-w-0 basis-full flex-col gap-1 md:flex-1 md:basis-0">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">{title}</div>
          {children}
        </div>
        {metrics && (
          <div className="flex gap-3 text-xs text-muted-foreground tabular-nums md:w-48 md:shrink-0 md:flex-col md:items-end md:gap-0">
            {metrics}
          </div>
        )}
      </div>
    </li>
  );
}

function Hidden({ note = HIDDEN_NOTE }: { note?: string }) {
  return (
    <p className="flex items-center gap-2 text-muted-foreground">
      <EyeOff className="size-4 shrink-0" aria-hidden />
      {note}
    </p>
  );
}

function Collapsed({ label, value }: { label: string; value: unknown }) {
  return (
    <details>
      <summary className="cursor-pointer text-muted-foreground">{label}</summary>
      <ScrollArea
        as="pre"
        size="sm"
        className="mt-1 max-h-80 rounded-md bg-muted p-2 text-xs whitespace-pre-wrap break-words"
        tabIndex={0}
      >
        {asText(value)}
      </ScrollArea>
    </details>
  );
}

function MessageEntry({ item }: { item: TraceMessageItem }) {
  const fromUser = item.role === "user";
  const Icon = fromUser ? User : Bot;
  return (
    <ItemFrame
      icon={<Icon className="size-4 shrink-0" aria-hidden />}
      title={<span className="font-semibold">{fromUser ? "Người dùng" : "Trợ lý AI"}</span>}
      at={item.at}
    >
      {item.withheld ? <Hidden /> : <p className="whitespace-pre-wrap break-words">{item.content}</p>}
    </ItemFrame>
  );
}

function DecisionBadges({ item }: { item: TraceToolItem }) {
  if (item.state === "not_run") return <Badge>Không thực thi</Badge>;
  if (item.state === "waiting") return <Badge>Đang chờ hệ thống ngoài</Badge>;
  if (!item.decision) return <Badge tone="danger">Chưa hoàn tất</Badge>;
  return (
    <>
      <Badge tone={decisionTone(item.decision)}>{decisionLabel(item.decision)}</Badge>
      {item.guard_outcome && item.guard_outcome !== "allow" && item.guard_outcome !== item.decision && (
        <Badge tone="warning">Quy tắc đánh giá: {decisionLabel(item.guard_outcome)}</Badge>
      )}
    </>
  );
}

function ToolEntry({ item }: { item: TraceToolItem }) {
  const hasArguments = Object.keys(item.arguments).length > 0;
  return (
    <ItemFrame
      icon={<Wrench className="size-4 shrink-0" aria-hidden />}
      title={
        <>
          <span className="font-semibold break-all">{item.tool_name}</span>
          <DecisionBadges item={item} />
          {item.rule_ids.length > 0 && <span className="text-xs">Quy tắc: {item.rule_ids.join(", ")}</span>}
          {item.shadow_violations.length > 0 && (
            <span className="text-xs">Vi phạm được cho qua: {item.shadow_violations.join(", ")}</span>
          )}
        </>
      }
      at={item.at}
      metrics={item.latency_ms !== null && <span>{formatCount(item.latency_ms)} ms</span>}
    >
      {item.state === "not_run" && (
        <p className="text-muted-foreground">Hết ngân sách của lượt, đang chờ xác minh hoặc lượt bị ngắt.</p>
      )}
      {item.withheld && <Hidden note={item.result ? PARTLY_HIDDEN_NOTE : HIDDEN_NOTE} />}
      {hasArguments && <Collapsed label="Tham số" value={item.arguments} />}
      {item.result && <Collapsed label="Kết quả" value={item.result} />}
      {item.children.length > 0 && (
        <ol aria-label={`Lời gọi con của ${item.tool_name}`} className="pl-4">
          {item.children.map((child, index) => (
            <ToolEntry key={index} item={child} />
          ))}
        </ol>
      )}
    </ItemFrame>
  );
}

function LlmEntry({ item }: { item: TraceLlmItem }) {
  return (
    <ItemFrame
      icon={<Cpu className="size-4 shrink-0" aria-hidden />}
      title={
        <>
          <span>Gọi LLM: {purposeLabel(item.purpose)}</span>
          <span className="text-xs text-muted-foreground">{item.model}</span>
          {item.error && <Badge tone="danger">Lỗi: {item.error}</Badge>}
        </>
      }
      at={item.at}
      metrics={
        <>
          <p>{formatCount(item.latency_ms)} ms</p>
          <p>{item.cost_usd === null ? "chưa có giá" : formatCost(item.cost_usd)}</p>
        </>
      }
    >
      <p className="text-xs text-muted-foreground tabular-nums">
        {formatCount(item.prompt_tokens)} token vào ({formatCount(item.cache_hit_tokens)} từ cache),{" "}
        {formatCount(item.completion_tokens)} token ra
      </p>
    </ItemFrame>
  );
}

function EventEntry({ item }: { item: TraceEventItem }) {
  return (
    <ItemFrame
      icon={<Bell className="size-4 shrink-0" aria-hidden />}
      title={
        <>
          <span className="font-semibold">Sự kiện hệ thống: {eventLabel(item.event)}</span>
          <Badge tone={item.delivered_at ? "neutral" : "info"}>
            {item.delivered_at ? "Đã báo cho trợ lý" : "Chưa báo cho trợ lý"}
          </Badge>
        </>
      }
      at={item.at}
    >
      <Collapsed label="Dữ liệu" value={item.payload} />
    </ItemFrame>
  );
}

export function TimelineEntry({ item }: { item: TraceItem }) {
  switch (item.kind) {
    case "message":
      return <MessageEntry item={item} />;
    case "tool":
      return <ToolEntry item={item} />;
    case "llm":
      return <LlmEntry item={item} />;
    case "event":
      return <EventEntry item={item} />;
  }
}
