import {
  AlertTriangle,
  Ban,
  ChevronDown,
  ChevronUp,
  ChevronsUp,
  CircleCheck,
  CircleDot,
  CircleMinus,
  CircleX,
  Clock,
  FileX,
  Hourglass,
  TimerOff,
  UserCheck,
  Equal,
  ListChecks,
  Loader,
  ShieldQuestion,
  type LucideIcon,
} from "lucide-react";
import type { ApprovalStatus, Priority, TicketStatus } from "@/api/types";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Tooltip } from "@/components/ui/tooltip";
import { formatDateTime } from "@/lib/format";
import { approvalStatusLabel, PRIORITY_LABEL, statusLabel } from "@/lib/labels";
import { readSla, type SlaInput, type SlaTone } from "@/lib/sla";
import { cn } from "@/lib/utils";

const BADGE_ICON_CLASS = "size-3.5";

export interface Appearance {
  tone: BadgeTone;
  icon: LucideIcon;
}

export const STATUS_APPEARANCE: Record<TicketStatus, Appearance> = {
  new: { tone: "info", icon: CircleDot },
  triaged: { tone: "info", icon: ListChecks },
  in_progress: { tone: "info", icon: Loader },
  pending_approval: { tone: "warning", icon: ShieldQuestion },
  pending_user: { tone: "warning", icon: Clock },
  resolved: { tone: "success", icon: CircleCheck },
  closed: { tone: "neutral", icon: CircleMinus },
  rejected: { tone: "danger", icon: CircleX },
  cancelled: { tone: "neutral", icon: Ban },
};

export const PRIORITY_APPEARANCE: Record<Priority, Appearance> = {
  P1: { tone: "danger", icon: ChevronsUp },
  P2: { tone: "warning", icon: ChevronUp },
  P3: { tone: "neutral", icon: Equal },
  P4: { tone: "neutral", icon: ChevronDown },
};

export const APPROVAL_STATUS_APPEARANCE: Record<ApprovalStatus, Appearance> = {
  pending: { tone: "warning", icon: Hourglass },
  approved: { tone: "info", icon: UserCheck },
  executed: { tone: "success", icon: CircleCheck },
  rejected: { tone: "danger", icon: CircleX },
  expired: { tone: "neutral", icon: TimerOff },
  execution_failed: { tone: "danger", icon: FileX },
};

const ICON_TONE: Record<BadgeTone, string> = {
  neutral: "text-muted-foreground",
  info: "text-info",
  success: "text-success",
  warning: "text-warning",
  danger: "text-destructive",
};

/** A status in a table stays quiet: the shape and colour of the icon next to plain words, no fill. */
export function StatusMark({ appearance, children }: { appearance: Appearance; children: string }) {
  const Icon = appearance.icon;
  return (
    <span className="flex w-fit items-center gap-1 whitespace-nowrap">
      <Icon className={cn(BADGE_ICON_CLASS, ICON_TONE[appearance.tone])} aria-hidden />
      {children}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const appearance = STATUS_APPEARANCE[status as TicketStatus];
  if (!appearance) return <Badge>{statusLabel(status)}</Badge>;
  return <StatusMark appearance={appearance}>{statusLabel(status)}</StatusMark>;
}

/** Only P1 is loud; the other levels differ by the shape of the icon and the code. */
export function PriorityBadge({ priority }: { priority: string }) {
  const appearance = PRIORITY_APPEARANCE[priority as Priority];
  if (!appearance) return <Badge>{priority}</Badge>;
  const Icon = appearance.icon;
  return (
    <span
      className={cn(
        "flex w-fit items-center gap-1 whitespace-nowrap tabular-nums",
        priority === "P1" && "font-semibold text-destructive",
      )}
    >
      <Icon className={cn(BADGE_ICON_CLASS, ICON_TONE[appearance.tone])} aria-hidden />
      {priority}
      <span className="sr-only">{PRIORITY_LABEL[priority as Priority]}</span>
    </span>
  );
}

export function SlaBreachedBadge() {
  return (
    <Badge tone="danger" icon={<AlertTriangle className={BADGE_ICON_CLASS} aria-hidden />}>
      Quá hạn
    </Badge>
  );
}

export function ApprovalStatusBadge({ status }: { status: string }) {
  const appearance = APPROVAL_STATUS_APPEARANCE[status as ApprovalStatus];
  if (!appearance) return <Badge>{approvalStatusLabel(status)}</Badge>;
  return <StatusMark appearance={appearance}>{approvalStatusLabel(status)}</StatusMark>;
}

const SLA_TONE_CLASS: Record<SlaTone, string> = {
  normal: "",
  warning: "font-medium text-warning",
  danger: "font-medium text-destructive",
};

/** Words of the tooltip: the span is wall-clock time, the deadline itself is counted in working hours by the server. */
const SLA_CAVEAT = "Thời gian còn lại tính theo giờ đồng hồ; hạn SLA thực tế tính theo giờ làm việc nên có thể lệch.";

interface SlaTextProps extends SlaInput {
  now: Date;
  /** Said before the span, such as "Hạn SLA", where the column header does not name it. */
  label?: string;
}

/** The resolution deadline as a span relative to `now`, with the exact moment in the tooltip and for screen readers. */
export function SlaText({ now, label, ...input }: SlaTextProps) {
  const reading = readSla(input, now);
  const exact = `Hạn xử lý ${formatDateTime(input.due)}`;
  return (
    <Tooltip content={`${exact}. ${SLA_CAVEAT}`}>
      <span className={cn("inline-flex items-center gap-1 whitespace-nowrap", SLA_TONE_CLASS[reading.tone])}>
        {reading.kind === "overdue" && <AlertTriangle className={BADGE_ICON_CLASS} aria-hidden />}
        {label && `${label}: `}
        {reading.text}
        {(reading.kind === "running" || reading.kind === "overdue") && (
          <span className="sr-only">, {exact.toLowerCase()}</span>
        )}
      </span>
    </Tooltip>
  );
}
