import {
  CheckSquare,
  House,
  LayoutList,
  ListTree,
  MessageSquare,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  ScrollText,
  ShieldAlert,
  Ticket,
  Users,
  type LucideIcon,
} from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { SidebarAccount } from "@/app/Account";
import { BrandMark, HomeLink } from "@/components/BrandMark";
import { SearchDialog } from "@/components/TicketSearch";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tooltip } from "@/components/ui/tooltip";
import { IT_ADMIN_ROLE, useMe } from "@/features/auth/session";
import { ROUTES } from "@/lib/routes";
import { cn } from "@/lib/utils";

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  badge?: number;
  /** Paths under `to` that belong to other items, so two are not both marked as the current page. */
  exceptUnder?: string[];
  group?: NavGroup;
}

/** Named blocks of the menu; a name is shown only when the person has more than one of them. */
type NavGroup = "Việc của tôi" | "Hỗ trợ IT" | "Quản trị";

type NavLayout = "expanded" | "collapsed" | "bottom";

/** Chosen from the path, not from NavLink: a Tooltip around NavLink replaces its className function and the active mark is lost. */
function isActivePath(current: string, target: string): boolean {
  // The home page is a prefix of nothing: every path starts with "/".
  return current === target || (target !== "/" && current.startsWith(`${target}/`));
}

const PENDING_APPROVALS_TEXT = "yêu cầu chờ duyệt";

function CountBadge({ count, layout }: { count: number; layout: NavLayout }) {
  return (
    <span
      className={cn(
        "rounded-sm bg-brand px-1 text-xs font-medium text-brand-foreground tabular-nums",
        layout === "expanded" ? "ml-auto" : "absolute top-0.5 right-0.5",
      )}
    >
      {count} <span className="sr-only">{PENDING_APPROVALS_TEXT}</span>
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

const BOTTOM_ENTRY =
  "relative flex h-full min-w-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-md text-center text-xs leading-tight text-secondary-foreground hover:bg-accent";
/** The current entry is told by its fill, its weight and `aria-current`; on the phone bar the fill is only behind the icon. */
const ACTIVE_ENTRY = "bg-selected font-medium text-foreground hover:bg-selected";
const ACTIVE_BOTTOM_ENTRY = "font-medium text-foreground";

function BottomIcon({ icon: Icon, active }: { icon: LucideIcon; active: boolean }) {
  return (
    <span className={cn("rounded-full px-4 py-0.5", active && "bg-selected")}>
      <Icon className="size-5" aria-hidden />
    </span>
  );
}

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
        layout === "bottom"
          ? BOTTOM_ENTRY
          : "relative flex h-8 items-center gap-2 rounded-md px-2 text-sm text-secondary-foreground hover:bg-accent pointer-coarse:h-11",
        layout === "collapsed" && "justify-center",
        active && (layout === "bottom" ? ACTIVE_BOTTOM_ENTRY : ACTIVE_ENTRY),
      )}
    >
      {layout === "bottom" ? (
        <BottomIcon icon={Icon} active={active} />
      ) : (
        <Icon className="size-4 shrink-0" aria-hidden />
      )}
      {layout !== "collapsed" && (
        <span className={layout === "bottom" ? "line-clamp-2" : "truncate"}>{item.label}</span>
      )}{" "}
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

function groupsOf(items: NavItem[]): { group: NavGroup | undefined; items: NavItem[] }[] {
  const groups: { group: NavGroup | undefined; items: NavItem[] }[] = [];
  for (const item of items) {
    const last = groups.at(-1);
    if (last && last.group === item.group) last.items.push(item);
    else groups.push({ group: item.group, items: [item] });
  }
  return groups;
}

/**
 * The whole height of the window: the product, the search and the collapse button on top, the menu
 * under them, the account at the foot.
 * Collapsed, the product and the button share one place: the button shows the logo, and its own icon once the bar is
 * pointed at or the button has the keyboard focus. A touch screen sees the logo and taps it.
 */
export function Sidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const groups = groupsOf(useNavItems());
  const searches = useMe().data?.is_it_staff === true;
  const layout: NavLayout = collapsed ? "collapsed" : "expanded";
  const named = groups.filter((entry) => entry.group).length > 1;
  const toggleLabel = collapsed ? "Mở rộng thanh điều hướng" : "Thu gọn thanh điều hướng";
  return (
    <aside
      data-sidebar=""
      className={cn(
        "group/sidebar sticky top-0 flex h-dvh shrink-0 flex-col border-r border-border bg-chrome",
        collapsed ? "w-12 pointer-coarse:w-16" : "w-48",
      )}
    >
      <div className={cn("flex h-11 shrink-0 items-center gap-1", collapsed ? "justify-center" : "pr-2 pl-3")}>
        {!collapsed && <HomeLink className="mr-auto" />}
        {!collapsed && searches && <SearchDialog />}
        <Tooltip content={toggleLabel} side="right">
          <Button
            variant="ghost"
            size="icon"
            aria-label={toggleLabel}
            aria-expanded={!collapsed}
            onClick={onToggle}
            className="group/toggle"
          >
            {collapsed ? (
              <>
                <BrandMark className="group-hover/sidebar:hidden group-focus-visible/toggle:hidden" />
                <PanelLeftOpen
                  className="hidden size-4 group-hover/sidebar:block group-focus-visible/toggle:block"
                  aria-hidden
                />
              </>
            ) : (
              <PanelLeftClose className="size-4" aria-hidden />
            )}
          </Button>
        </Tooltip>
      </div>
      {collapsed && searches && <SearchDialog className="mt-2 self-center" />}
      <ScrollArea size="sm" className="min-h-0 flex-1 p-2">
        <nav aria-label="Chính" className={cn("flex flex-col", named || collapsed ? "gap-2" : "gap-1")}>
          {groups.map(({ group, items }) => (
            <div key={group ?? ""} className={cn(collapsed && "border-b border-border pb-2 last:border-b-0")}>
              {named && group && !collapsed && (
                <p id={`nav-${group}`} className="px-2 pt-2 pb-1 text-xs font-medium text-muted-foreground">
                  {group}
                </p>
              )}
              <ul
                aria-labelledby={named && group && !collapsed ? `nav-${group}` : undefined}
                className="flex flex-col gap-1"
              >
                {items.map((item) => (
                  <NavItemLink key={item.to} item={item} layout={layout} />
                ))}
              </ul>
            </div>
          ))}
        </nav>
      </ScrollArea>
      <SidebarAccount collapsed={collapsed} />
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
        <DropdownMenuTrigger className={cn(BOTTOM_ENTRY, current && ACTIVE_BOTTOM_ENTRY)}>
          <BottomIcon icon={MoreHorizontal} active={current !== undefined} />
          <span>Thêm</span> {current ? <span className="sr-only">, đang ở {current.label}</span> : null}
        </DropdownMenuTrigger>
        <DropdownMenuContent side="top">
          {items.map((item) => (
            <DropdownMenuItem key={item.to} asChild className={cn("h-11 gap-3", item === current && ACTIVE_ENTRY)}>
              <Link to={item.to} aria-current={item === current ? "page" : undefined}>
                <item.icon className="size-4 shrink-0" aria-hidden />
                {item.label}
              </Link>
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
    </li>
  );
}

/** On a phone the queue is the daily work of IT staff, so their own tickets give up the place on the bar. */
function bottomOrder(items: NavItem[]): NavItem[] {
  if (!items.some((item) => item.to === ROUTES.desk)) return items;
  return [...items.filter((item) => item.to !== ROUTES.tickets), ...items.filter((item) => item.to === ROUTES.tickets)];
}

export function BottomNav() {
  const items = bottomOrder(useNavItems());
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
