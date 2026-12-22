import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, CircleUserRound, LogOut, KeyRound, ShieldCheck, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { HeaderSearch } from "@/components/HeaderSearch";
import { BrandMark } from "@/components/BrandMark";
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
import { APP_NAME, pageTitle } from "@/lib/pageTitle";
import { NARROW_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { cn } from "@/lib/utils";

const SIDEBAR_STORAGE_KEY = "sidebar-collapsed";
const LOGIN_PATH = "/login";

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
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
      <Button asChild variant="shell" size="sm">
        <Link to="/login">Đăng nhập</Link>
      </Button>
    );
  }
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="shell" size="sm" aria-label={`Tài khoản ${me.full_name}`}>
          <CircleUserRound className="size-4 sm:hidden" aria-hidden />
          <span className="max-w-40 truncate max-sm:hidden">{me.full_name}</span>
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
  const { pathname } = useLocation();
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
  useEffect(() => {
    document.title = pageTitle(pathname);
  }, [pathname]);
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
        <header data-shell className="sticky top-0 z-20 flex h-(--header-height) items-center gap-2 bg-shell px-2 text-shell-foreground">
          {showSidebar && (
            <Tooltip content={toggleLabel}>
              <Button variant="shell" size="icon" aria-label={toggleLabel} aria-expanded={!collapsed} onClick={toggleSidebar}>
                <ToggleIcon className="size-5" aria-hidden />
              </Button>
            </Tooltip>
          )}
          <Link to="/" className="flex h-8 shrink-0 items-center gap-2 rounded-md px-1 font-semibold pointer-coarse:h-11">
            <BrandMark />
            {/* IT has the search box in the header, which needs this room on a phone. */}
            <span className={cn(me.data?.is_it_staff && "max-sm:sr-only")}>{APP_NAME}</span>
          </Link>
          {me.data?.is_it_staff ? <HeaderSearch /> : null}
          <div className="ml-auto flex items-center gap-1">
            <ThemeToggle />
            <AccountMenu onLogout={() => logout.mutate()} loggingOut={logout.isPending} />
          </div>
        </header>
        <div className="flex flex-1">
          {showSidebar && <Sidebar collapsed={collapsed} />}
          <div className="min-w-0 flex-1" data-bottom-nav={showBottomNav ? "" : undefined}>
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
