import {
  CheckSquare,
  House,
  LayoutList,
  ListTree,
  MessageSquare,
  RefreshCw,
  ScrollText,
  ShieldAlert,
  Ticket,
  Users,
  type LucideIcon,
} from "lucide-react";
import { IT_ADMIN_ROLE, useMe } from "@/features/auth/session";
import { ROUTES } from "@/lib/routes";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  badge?: number;
  /** Paths under `to` that belong to other items, so two are not both marked as the current page. */
  exceptUnder?: string[];
  group?: NavGroup;
}

/** Named blocks of the menu; a name is shown only when the person has more than one of them. */
export type NavGroup = "Việc của tôi" | "Hỗ trợ IT" | "Quản trị";

/** Empty until the session is known, so the bar does not grow when the user's own sections arrive. */
export function useNavItems(): NavItem[] {
  const session = useMe();
  const me = session.data;
  if (session.isPending) return [];
  const mine: NavGroup = "Việc của tôi";
  const admin: NavGroup = "Quản trị";
  const items: NavItem[] = [
    { to: "/", label: "Trang chủ", icon: House },
    { to: ROUTES.chat, label: "Chat", icon: MessageSquare, group: mine },
  ];
  if (me) {
    items.push(
      { to: ROUTES.tickets, label: "Ticket", icon: Ticket, group: mine },
      { to: ROUTES.approvals, label: "Phê duyệt", icon: CheckSquare, badge: me.pending_approvals, group: mine },
    );
    if (me.is_it_staff)
      items.push({
        to: ROUTES.desk,
        label: "Hàng đợi",
        icon: LayoutList,
        exceptUnder: [ROUTES.audit, ROUTES.lockedAccounts, ROUTES.trace, ROUTES.sync],
        group: "Hỗ trợ IT",
      });
    if (me.can_manage_people) items.push({ to: ROUTES.people, label: "Nhân sự", icon: Users, group: admin });
    if (me.role === IT_ADMIN_ROLE) {
      items.push(
        { to: ROUTES.audit, label: "Nhật ký kiểm toán", icon: ScrollText, group: admin },
        { to: ROUTES.lockedAccounts, label: "Tài khoản bị khóa", icon: ShieldAlert, group: admin },
        { to: ROUTES.trace, label: "Trace hội thoại", icon: ListTree, group: admin },
        { to: ROUTES.sync, label: "Đồng bộ", icon: RefreshCw, group: admin },
      );
    }
  }
  return items;
}
