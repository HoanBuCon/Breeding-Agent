import { CircleCheck, CircleMinus, CircleX, Clock, TriangleAlert } from "lucide-react";
import type { SyncState } from "@/api/types";
import type { Appearance } from "@/components/TicketBadges";

export const SYNC_STATE: Record<SyncState, { label: string; appearance: Appearance }> = {
  pending: { label: "Đang chờ", appearance: { tone: "info", icon: Clock } },
  failed: { label: "Lỗi", appearance: { tone: "danger", icon: CircleX } },
  conflict: { label: "Xung đột", appearance: { tone: "warning", icon: TriangleAlert } },
  synced: { label: "Đã đồng bộ", appearance: { tone: "success", icon: CircleCheck } },
  skipped: { label: "Không đồng bộ", appearance: { tone: "neutral", icon: CircleMinus } },
};
