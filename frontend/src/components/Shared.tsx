import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { TicketEvent } from "@/api/types";
import { formatDateTime, statusLabel } from "@/lib/format";

export function PageShell({
  title,
  back,
  children,
}: {
  title: string;
  back?: { to: string; label: string };
  children: ReactNode;
}) {
  return (
    <main className="mx-auto max-w-5xl p-4">
      {back && (
        <Link to={back.to} className="mb-2 inline-flex items-center gap-1 text-sm text-primary">
          <ArrowLeft className="h-4 w-4" aria-hidden /> {back.label}
        </Link>
      )}
      <h1 className="mb-4 text-lg font-semibold">{title}</h1>
      {children}
    </main>
  );
}

export const AI_SUMMARY_LABEL = "AI tóm tắt — chưa kiểm chứng";

/** Text the agent wrote about a person's claim, shown as plain text under a fixed label (FR-AGT-12). */
export function AiSummary({ text, label }: { text: string | null | undefined; label?: string }) {
  if (!text) return null;
  return (
    <section className="rounded-md border border-dashed border-amber-400 bg-amber-50 p-3" aria-label="Tóm tắt do AI">
      <p className="mb-1 text-xs font-semibold text-amber-800">{label || AI_SUMMARY_LABEL}</p>
      <p className="whitespace-pre-wrap text-sm">{text}</p>
    </section>
  );
}

const EVENT_LABEL: Record<string, string> = {
  created: "Tạo ticket",
  status_changed: "Đổi trạng thái",
  assigned: "Nhận việc",
  triaged: "Phân loại",
  comment: "Ghi chú",
  approval_requested: "Yêu cầu phê duyệt",
  approval_decided: "Kết quả phê duyệt",
  escalated: "Chuyển cấp",
  priority_changed: "Đổi ưu tiên",
  sla_paused: "Tạm dừng SLA",
  sla_resumed: "Tiếp tục SLA",
  sla_breached: "Quá hạn SLA",
  linked: "Liên kết ticket",
  reopened: "Mở lại",
  cancelled: "Hủy",
};

function describePayload(payload: Record<string, unknown>): string {
  const parts: string[] = [];
  if (typeof payload.from === "string" && typeof payload.to === "string") {
    parts.push(`${statusLabel(payload.from)} -> ${statusLabel(payload.to)}`);
  }
  for (const key of ["note", "text", "approval_number", "outcome", "priority"]) {
    const value = payload[key];
    if (typeof value === "string" || typeof value === "number") parts.push(`${key === "note" || key === "text" ? "" : `${key}: `}${value}`);
  }
  return parts.join(" · ");
}

export function EventList({ events }: { events: readonly TicketEvent[] }) {
  if (events.length === 0) return <p className="text-sm text-muted-foreground">Chưa có sự kiện.</p>;
  return (
    <ol className="space-y-2 text-sm">
      {events.map((event, index) => (
        <li key={index} className="flex flex-wrap gap-x-3">
          <span className="w-32 text-xs text-muted-foreground">{formatDateTime(event.created_at)}</span>
          <span className="font-medium">{EVENT_LABEL[event.event_type] ?? event.event_type}</span>
          <span className="text-muted-foreground">{describePayload(event.payload)}</span>
        </li>
      ))}
    </ol>
  );
}
