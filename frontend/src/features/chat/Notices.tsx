import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { statusLabel } from "@/lib/format";
import type { Notice } from "./events";

const OUTCOME_LABEL = {
  executed: { text: "Đã duyệt", tone: "success" },
  rejected: { text: "Bị từ chối", tone: "danger" },
  execution_failed: { text: "Đã duyệt nhưng chưa thực hiện được", tone: "warning" },
  unknown: { text: "Có kết quả mới", tone: "neutral" },
} as const;

export function NoticeCard({ notice }: { notice: Notice }) {
  if (notice.kind === "ticket_status") {
    const link = (
      <Link to={`/tickets/${notice.ticketNumber}`} className="text-primary underline">
        {notice.ticketNumber}
      </Link>
    );
    return (
      <div className="border-l-2 border-border-strong py-0.5 pl-3 text-cell" role="status">
        {notice.toStatus === null ? (
          <p className="font-medium">Cập nhật về {link}</p>
        ) : (
          <p>
            Ticket {link} chuyển sang trạng thái <strong>{statusLabel(notice.toStatus)}</strong>.
          </p>
        )}
        {notice.note && <p className="mt-1 whitespace-pre-wrap break-words">{notice.note}</p>}
      </div>
    );
  }
  const outcome = OUTCOME_LABEL[notice.outcome];
  return (
    <div className="border-l-2 border-border-strong py-0.5 pl-3 text-cell" role="status">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">Kết quả phê duyệt {notice.approvalNumber}</span>
        <Badge tone={outcome.tone}>{outcome.text}</Badge>
      </div>
      {notice.subject && <p className="mt-1">Nội dung: {notice.subject}</p>}
      {notice.detail && <p className="mt-1 text-muted-foreground">{notice.detail}</p>}
      {notice.outcome === "rejected" && notice.rejectionReason && (
        <p className="mt-1 whitespace-pre-wrap break-words">
          <span className="text-muted-foreground">Lý do từ chối:</span> {notice.rejectionReason}
        </p>
      )}
      {notice.ticketNumber && (
        <p className="mt-1">
          Ticket:{" "}
          <Link to={`/tickets/${notice.ticketNumber}`} className="text-primary underline">
            {notice.ticketNumber}
          </Link>
        </p>
      )}
    </div>
  );
}
