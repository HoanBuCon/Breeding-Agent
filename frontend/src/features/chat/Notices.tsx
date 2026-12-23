import { Bell } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { statusLabel } from "@/lib/labels";
import { ticketPath } from "@/lib/routes";
import type { Notice } from "./events";

const OUTCOME_LABEL = {
  executed: { text: "Đã duyệt", tone: "success" },
  rejected: { text: "Bị từ chối", tone: "danger" },
  execution_failed: { text: "Đã duyệt nhưng chưa thực hiện được", tone: "warning" },
  unknown: { text: "Có kết quả mới", tone: "neutral" },
} as const;

/** Something the system says between the messages: small text beside a bell, not another bubble. */
function NoticeRow({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-2 text-cell" role="status">
      <Bell className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export function NoticeCard({ notice }: { notice: Notice }) {
  if (notice.kind === "ticket_status") {
    const link = (
      <Link to={ticketPath(notice.ticketNumber)} className="link">
        {notice.ticketNumber}
      </Link>
    );
    return (
      <NoticeRow>
        {notice.toStatus === null ? (
          <p className="font-medium">Cập nhật về {link}</p>
        ) : (
          <p>
            Ticket {link} chuyển sang trạng thái <strong>{statusLabel(notice.toStatus)}</strong>.
          </p>
        )}
        {notice.note && <p className="mt-1 whitespace-pre-wrap break-words">{notice.note}</p>}
      </NoticeRow>
    );
  }
  const outcome = OUTCOME_LABEL[notice.outcome];
  return (
    <NoticeRow>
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
          <Link to={ticketPath(notice.ticketNumber)} className="link">
            {notice.ticketNumber}
          </Link>
        </p>
      )}
    </NoticeRow>
  );
}
