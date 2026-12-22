import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, LogOut, KeyRound, ShieldCheck, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { Fragment, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { HeaderSearch } from "@/components/HeaderSearch";
import { BottomNav, Sidebar } from "@/components/Sidebar";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tooltip, TooltipProvider } from "@/components/ui/tooltip";
import { ME_KEY, useMe } from "@/features/auth/session";
import { breadcrumbFor } from "@/lib/breadcrumb";
import { NARROW_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { cn } from "@/lib/utils";

const SIDEBAR_STORAGE_KEY = "sidebar-collapsed";
const IT_PORTAL_PREFIX = "/desk";
const LOGIN_PATH = "/login";

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

function Breadcrumb({ pathname, state }: { pathname: string; state: unknown }) {
  const crumbs = breadcrumbFor(pathname, state);
  if (crumbs.length === 0) return null;
  return (
    <nav aria-label="Đường dẫn" className="flex h-(--breadcrumb-height) items-center border-b border-border bg-card px-4 text-sm">
      <ol className="flex flex-wrap items-center gap-2 text-muted-foreground">
        {crumbs.map((crumb, index) => {
          const last = index === crumbs.length - 1;
          return (
            <Fragment key={crumb.label}>
              {index > 0 && <li aria-hidden>/</li>}
              <li className={last ? "font-medium text-foreground tabular-nums" : undefined} aria-current={last ? "page" : undefined}>
                {crumb.to ? (
                  <Link to={crumb.to} className="text-primary hover:underline">
                    {crumb.label}
                  </Link>
                ) : (
                  crumb.label
                )}
              </li>
            </Fragment>
          );
        })}
      </ol>
    </nav>
  );
}

function AccountMenu({ onLogout, loggingOut }: { onLogout: () => void; loggingOut: boolean }) {
  const session = useMe();
  const me = session.data;
  const navigate = useNavigate();
  const { pathname } = useLocation();
  if (session.isPending) return null;
  if (!me) {
    if (pathname === LOGIN_PATH) return null;
    return (
      <Button asChild variant="outline" size="sm">
        <Link to="/login">Đăng nhập</Link>
      </Button>
    );
  }
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="sm" aria-label={`Tài khoản ${me.full_name}`}>
          <span className="max-w-24 truncate sm:max-w-40">{me.full_name}</span>
          <ChevronDown className="size-4" aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent>
        <DropdownMenuLabel>
          {me.full_name} <span className="tabular-nums">({me.employee_code})</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate("/access")}>
          <ShieldCheck className="size-4" aria-hidden /> Quyền của tôi
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => navigate("/change-password")}>
          <KeyRound className="size-4" aria-hidden /> Đổi mật khẩu
        </DropdownMenuItem>
        <DropdownMenuItem disabled={loggingOut} onSelect={onLogout}>
          <LogOut className="size-4" aria-hidden /> Đăng xuất
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function Layout() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { pathname, state } = useLocation();
  const me = useMe();
  const narrow = useMediaQuery(NARROW_QUERY);
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const logout = useMutation({
    mutationFn: api.logout,
    onSettled: () => {
      queryClient.clear();
      queryClient.setQueryData(ME_KEY, null);
      navigate("/login", { replace: true });
    },
  });

  const toggleSidebar = () => {
    const next = !collapsed;
    setCollapsed(next);
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(next));
    } catch {
      // Storage can be refused; the sidebar then resets on reload.
    }
  };
  const ToggleIcon = collapsed ? PanelLeftOpen : PanelLeftClose;
  const toggleLabel = collapsed ? "Mở rộng thanh điều hướng" : "Thu gọn thanh điều hướng";
  const density = pathname.startsWith(IT_PORTAL_PREFIX) ? "compact" : "comfortable";
  const visitorOnLogin = pathname === LOGIN_PATH && !me.data;
  const showSidebar = !narrow && !visitorOnLogin;
  const showBottomNav = narrow && !visitorOnLogin;

  return (
    <TooltipProvider>
      <div className="flex min-h-dvh flex-col">
        <a
          href="#main-content"
          className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
        >
          Bỏ qua điều hướng
        </a>
        <header className="sticky top-0 z-20 flex h-12 items-center gap-2 border-b border-border bg-card px-3">
          {showSidebar && (
            <Tooltip content={toggleLabel}>
              <Button variant="ghost" size="icon" aria-label={toggleLabel} aria-expanded={!collapsed} onClick={toggleSidebar}>
                <ToggleIcon className="size-5" aria-hidden />
              </Button>
            </Tooltip>
          )}
          {/* IT has the search box in the header, which needs this room on a phone. */}
          <span className={cn("font-semibold", me.data?.is_it_staff && "max-sm:sr-only")}>IT Helpdesk</span>
          {me.data?.is_it_staff ? <HeaderSearch /> : null}
          <div className="ml-auto flex items-center gap-1">
            <ThemeToggle />
            <AccountMenu onLogout={() => logout.mutate()} loggingOut={logout.isPending} />
          </div>
        </header>
        <div className="flex flex-1">
          {showSidebar && <Sidebar collapsed={collapsed} />}
          <div className="min-w-0 flex-1" data-density={density} data-bottom-nav={showBottomNav ? "" : undefined}>
            <Breadcrumb pathname={pathname} state={state} />
            <main id="main-content" tabIndex={-1} className="outline-none">
              <Outlet />
            </main>
          </div>
        </div>
        {showBottomNav && <BottomNav />}
      </div>
    </TooltipProvider>
  );
}
