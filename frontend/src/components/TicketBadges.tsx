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
import { approvalStatusLabel, PRIORITY_LABEL, statusLabel } from "@/lib/format";

const BADGE_ICON_CLASS = "size-3.5";

interface Appearance {
  tone: BadgeTone;
  icon: LucideIcon;
  strong?: boolean;
}

export const STATUS_APPEARANCE: Record<TicketStatus, Appearance> = {
  new: { tone: "info", icon: CircleDot },
  triaged: { tone: "info", icon: ListChecks },
  in_progress: { tone: "info", icon: Loader, strong: true },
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

export function StatusBadge({ status }: { status: string }) {
  const appearance = STATUS_APPEARANCE[status as TicketStatus];
  if (!appearance) return <Badge>{statusLabel(status)}</Badge>;
  const Icon = appearance.icon;
  return (
    <Badge tone={appearance.tone} emphasis={appearance.strong ? "strong" : "normal"} icon={<Icon className={BADGE_ICON_CLASS} aria-hidden />}>
      {statusLabel(status)}
    </Badge>
  );
}

export function PriorityBadge({ priority }: { priority: string }) {
  const appearance = PRIORITY_APPEARANCE[priority as Priority];
  if (!appearance) return <Badge>{priority}</Badge>;
  const Icon = appearance.icon;
  return (
    <Badge tone={appearance.tone} icon={<Icon className={BADGE_ICON_CLASS} aria-hidden />}>
      {priority}
      <span className="sr-only">{PRIORITY_LABEL[priority as Priority]}</span>
    </Badge>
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
  const Icon = appearance.icon;
  return (
    <Badge tone={appearance.tone} icon={<Icon className={BADGE_ICON_CLASS} aria-hidden />}>
      {approvalStatusLabel(status)}
    </Badge>
  );
}
