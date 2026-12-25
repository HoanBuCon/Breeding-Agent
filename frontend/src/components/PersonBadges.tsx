import { CircleCheck, CircleMinus, Clock, type LucideIcon } from "lucide-react";
import type { EmploymentStatus } from "@/api/types";
import { StatusMark } from "@/components/TicketBadges";
import type { BadgeTone } from "@/components/ui/badge";

const EMPLOYMENT: Record<EmploymentStatus, { label: string; tone: BadgeTone; icon: LucideIcon }> = {
  pre_hire: { label: "Chưa vào làm", tone: "info", icon: Clock },
  active: { label: "Đang làm việc", tone: "success", icon: CircleCheck },
  terminated: { label: "Đã nghỉ việc", tone: "neutral", icon: CircleMinus },
};

export function EmploymentBadge({ status }: { status: EmploymentStatus }) {
  const { label, ...appearance } = EMPLOYMENT[status];
  return <StatusMark appearance={appearance}>{label}</StatusMark>;
}
