import { CheckSquare, LayoutList, MessageSquare, ScrollText, ShieldAlert, Ticket, type LucideIcon } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { Tooltip } from "@/components/ui/tooltip";
import { IT_ADMIN_ROLE, useMe } from "@/features/auth/session";
import { cn } from "@/lib/utils";

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  badge?: number;
  /** Paths under `to` that belong to other items, so two are not both marked as the current page. */
  exceptUnder?: string[];
}

const AUDIT_PATH = "/desk/audit";
const SECURITY_HOLDS_PATH = "/desk/security-holds";

type NavLayout = "expanded" | "collapsed" | "bottom";

/** Chosen from the path, not from NavLink: a Tooltip around NavLink replaces its className function and the active mark is lost. */
function isActivePath(current: string, target: string): boolean {
  return current === target || current.startsWith(`${target}/`);
}

const PENDING_APPROVALS_TEXT = "yêu cầu chờ duyệt";

function CountBadge({ count, layout }: { count: number; layout: NavLayout }) {
  return (
    <span
      className={cn(
        "rounded-sm bg-primary px-1.5 text-xs font-medium text-primary-foreground tabular-nums",
        layout === "expanded" ? "ml-auto" : "absolute top-0.5 right-0.5",
      )}
    >
      {count}{" "}
      <span className="sr-only">{PENDING_APPROVALS_TEXT}</span>
    </span>
  );
}

/** Without a visible label the link needs a name of its own, and it must carry the count too. */
function collapsedName(item: NavItem): string {
  return item.badge ? `${item.label}, ${item.badge} ${PENDING_APPROVALS_TEXT}` : item.label;
}

function NavItemLink({ item, layout }: { item: NavItem; layout: NavLayout }) {
  const { pathname } = useLocation();
  const active = isActivePath(pathname, item.to) && !item.exceptUnder?.some((path) => isActivePath(pathname, path));
  const Icon = item.icon;
  const link = (
    <Link
      to={item.to}
      aria-label={layout === "collapsed" ? collapsedName(item) : undefined}
      aria-current={active ? "page" : undefined}
      className={cn(
        "relative flex items-center rounded-md text-secondary-foreground hover:bg-accent",
        layout === "bottom" ? "h-full min-w-0 flex-1 flex-col justify-center gap-0.5 text-center text-xs leading-tight" : "h-10 gap-3 px-3 text-sm",
        active && "bg-selected font-medium text-foreground",
      )}
    >
      <Icon className="size-5 shrink-0" aria-hidden />
      {layout !== "collapsed" && <span className={layout === "bottom" ? "line-clamp-2" : "truncate"}>{item.label}</span>}{" "}
      {item.badge ? <CountBadge count={item.badge} layout={layout} /> : null}
    </Link>
  );
  return (
    <li className={layout === "bottom" ? "flex min-w-0 flex-1" : undefined}>
      {layout === "collapsed" ? (
        <Tooltip content={item.label} side="right">
          {link}
        </Tooltip>
      ) : (
        link
      )}
    </li>
  );
}

/** Empty until the session is known, so the bar does not grow when the user's own sections arrive. */
function useNavItems(): NavItem[] {
  const session = useMe();
  const me = session.data;
  if (session.isPending) return [];
  const items: NavItem[] = [{ to: "/chat", label: "Chat", icon: MessageSquare }];
  if (me) {
    items.push(
      { to: "/tickets", label: "Ticket của tôi", icon: Ticket },
      { to: "/approvals", label: "Phê duyệt", icon: CheckSquare, badge: me.pending_approvals },
    );
    if (me.is_it_staff) items.push({ to: "/desk", label: "Cổng IT", icon: LayoutList, exceptUnder: [AUDIT_PATH, SECURITY_HOLDS_PATH] });
    if (me.role === IT_ADMIN_ROLE) {
      items.push(
        { to: AUDIT_PATH, label: "Nhật ký kiểm toán", icon: ScrollText },
        { to: SECURITY_HOLDS_PATH, label: "Tài khoản bị giữ", icon: ShieldAlert },
      );
    }
  }
  return items;
}

export function Sidebar({ collapsed }: { collapsed: boolean }) {
  const items = useNavItems();
  const layout: NavLayout = collapsed ? "collapsed" : "expanded";
  return (
    <aside
      className={cn(
        "sticky top-12 h-[calc(100dvh-var(--header-height))] shrink-0 overflow-y-auto border-r border-border bg-card p-2",
        collapsed ? "w-14" : "w-56",
      )}
    >
      <nav aria-label="Chính">
        <ul className="flex flex-col gap-1">
          {items.map((item) => (
            <NavItemLink key={item.to} item={item} layout={layout} />
          ))}
        </ul>
      </nav>
    </aside>
  );
}

export function BottomNav() {
  const items = useNavItems();
  return (
    <nav aria-label="Chính" className="sticky bottom-0 z-20 h-(--bottom-nav-height) border-t border-border bg-card">
      <ul className="flex h-full">
        {items.map((item) => (
          <NavItemLink key={item.to} item={item} layout="bottom" />
        ))}
      </ul>
    </nav>
  );
}
