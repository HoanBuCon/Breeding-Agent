import { CheckSquare, LayoutList, ListTree, MessageSquare, MoreHorizontal, ScrollText, ShieldAlert, Ticket, Users, type LucideIcon } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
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
const TRACE_PATH = "/desk/trace";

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

function isItemActive(item: NavItem, pathname: string): boolean {
  return isActivePath(pathname, item.to) && !item.exceptUnder?.some((path) => isActivePath(pathname, path));
}

const BOTTOM_ENTRY = "relative flex h-full min-w-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-md text-center text-xs leading-tight text-secondary-foreground hover:bg-accent";
const ACTIVE_ENTRY = "bg-selected font-medium text-foreground";

function NavItemLink({ item, layout }: { item: NavItem; layout: NavLayout }) {
  const { pathname } = useLocation();
  const active = isItemActive(item, pathname);
  const Icon = item.icon;
  const link = (
    <Link
      to={item.to}
      aria-label={layout === "collapsed" ? collapsedName(item) : undefined}
      aria-current={active ? "page" : undefined}
      className={cn(
        layout === "bottom" ? BOTTOM_ENTRY : "relative flex h-8 items-center gap-2.5 rounded-md px-2.5 text-sm text-secondary-foreground hover:bg-accent pointer-coarse:h-11",
        active && ACTIVE_ENTRY,
      )}
    >
      <Icon className={cn("shrink-0", layout === "bottom" ? "size-5" : "size-4")} aria-hidden />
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
    if (me.can_manage_people) items.push({ to: "/people", label: "Nhân sự", icon: Users });
    if (me.is_it_staff) items.push({ to: "/desk", label: "Cổng IT", icon: LayoutList, exceptUnder: [AUDIT_PATH, SECURITY_HOLDS_PATH, TRACE_PATH] });
    if (me.role === IT_ADMIN_ROLE) {
      items.push(
        { to: AUDIT_PATH, label: "Nhật ký kiểm toán", icon: ScrollText },
        { to: SECURITY_HOLDS_PATH, label: "Tài khoản bị giữ", icon: ShieldAlert },
        { to: TRACE_PATH, label: "Trace hội thoại", icon: ListTree },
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
        "sticky top-(--header-height) h-[calc(100dvh-var(--header-height))] shrink-0 overflow-y-auto border-r border-border bg-chrome p-2",
        collapsed ? "w-13" : "w-48",
      )}
    >
      <nav aria-label="Chính">
        <ul className="flex flex-col gap-0.5">
          {items.map((item) => (
            <NavItemLink key={item.to} item={item} layout={layout} />
          ))}
        </ul>
      </nav>
    </aside>
  );
}

/**
 * A phone fits about five entries; past this many, the rest move into a menu. An entry with a
 * badge must stay among the first ones, or its count is out of sight.
 */
const BOTTOM_LIMIT = 4;

function MoreMenu({ items }: { items: NavItem[] }) {
  const { pathname } = useLocation();
  const current = items.find((item) => isItemActive(item, pathname));
  return (
    <li className="flex min-w-0 flex-1">
      <DropdownMenu>
        <DropdownMenuTrigger className={cn(BOTTOM_ENTRY, current && ACTIVE_ENTRY)}>
          <MoreHorizontal className="size-5 shrink-0" aria-hidden />
          <span>Thêm</span>{" "}
          {current ? <span className="sr-only">, đang ở {current.label}</span> : null}
        </DropdownMenuTrigger>
        <DropdownMenuContent side="top">
          {items.map((item) => (
            <DropdownMenuItem key={item.to} asChild className={cn("h-11 gap-3", item === current && ACTIVE_ENTRY)}>
              <Link to={item.to} aria-current={item === current ? "page" : undefined}>
                <item.icon className="size-5 shrink-0" aria-hidden />
                {item.label}
              </Link>
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
    </li>
  );
}

export function BottomNav() {
  const items = useNavItems();
  const rest = items.slice(BOTTOM_LIMIT);
  return (
    <nav aria-label="Chính" className="sticky bottom-0 z-20 h-(--bottom-nav-height) border-t border-border bg-card">
      <ul className="flex h-full">
        {items.slice(0, BOTTOM_LIMIT).map((item) => (
          <NavItemLink key={item.to} item={item} layout="bottom" />
        ))}
        {rest.length > 0 && <MoreMenu items={rest} />}
      </ul>
    </nav>
  );
}
