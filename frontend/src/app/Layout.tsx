import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, CircleUserRound, LogOut, KeyRound, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { User } from "@/api/types";
import { HeaderSearch } from "@/components/HeaderSearch";
import { HomeLink } from "@/components/BrandMark";
import { BottomNav, Sidebar } from "@/app/Sidebar";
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
import { TooltipProvider } from "@/components/ui/tooltip";
import { useMe, useSignInMethod } from "@/features/auth/session";
import { pageTitle } from "@/lib/pageTitle";
import { ROUTES } from "@/lib/routes";
import { COMPACT_QUERY, NARROW_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { cn } from "@/lib/utils";

const SIDEBAR_STORAGE_KEY = "sidebar-collapsed";

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

interface AccountMenuProps {
  onLogout: () => void;
  loggingOut: boolean;
}

function AccountMenu(props: AccountMenuProps) {
  const session = useMe();
  const me = session.data;
  const { pathname } = useLocation();
  if (session.isPending) return null;
  if (!me) {
    if (pathname === ROUTES.login) return null;
    return (
      <Button asChild variant="ghost" size="sm">
        <Link to={ROUTES.login}>Đăng nhập</Link>
      </Button>
    );
  }
  return <SignedInMenu me={me} {...props} />;
}

function SignedInMenu({ me, onLogout, loggingOut }: AccountMenuProps & { me: User }) {
  const { external } = useSignInMethod();
  const navigate = useNavigate();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="sm" aria-label={`Tài khoản ${me.full_name}`}>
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
        <DropdownMenuItem onSelect={() => navigate(ROUTES.access)}>
          <ShieldCheck className="size-4" aria-hidden /> Quyền của tôi
        </DropdownMenuItem>
        {!external && (
          <DropdownMenuItem onSelect={() => navigate(ROUTES.changePassword)}>
            <KeyRound className="size-4" aria-hidden /> Đổi mật khẩu
          </DropdownMenuItem>
        )}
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
  const compact = useMediaQuery(COMPACT_QUERY);
  const [collapsedWide, setCollapsedWide] = useState(readCollapsed);
  // On a tablet the menu is opened for one choice: the page it leads to mounts a new frame (`App`
  // keys it by address), with the menu closed again.
  const [openOnTablet, setOpenOnTablet] = useState(false);
  const collapsed = compact ? !openOnTablet : collapsedWide;
  const logout = useMutation({
    mutationFn: api.logout,
    onSettled: () => {
      queryClient.clear();
      queryClient.setQueryData(queryKeys.me, null);
      navigate(ROUTES.login, { replace: true });
    },
  });

  const [searchOpen, setSearchOpen] = useState(false);
  const toggleSidebar = () => {
    const next = !collapsed;
    if (compact) {
      setOpenOnTablet(!next);
      return;
    }
    setCollapsedWide(next);
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(next));
    } catch {
      // Storage can be refused; the sidebar then resets on reload.
    }
  };
  useEffect(() => {
    document.title = pageTitle(pathname);
  }, [pathname]);
  const visitorOnLogin = pathname === ROUTES.login && !me.data;
  const showSidebar = !narrow && !visitorOnLogin;
  const showBottomNav = narrow && !visitorOnLogin;
  const searches = me.data?.is_it_staff === true;
  // On a phone the open search box takes the whole header; the rest comes back when it closes.
  const searchTakesHeader = searches && narrow && searchOpen;
  const showHomeLink = !showSidebar && !searchTakesHeader;

  return (
    <TooltipProvider>
      <div className="flex min-h-dvh">
        <a
          href="#main-content"
          className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
        >
          Bỏ qua điều hướng
        </a>
        {showSidebar && <Sidebar collapsed={collapsed} onToggle={toggleSidebar} />}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-20 flex h-(--header-height) shrink-0 items-center gap-2 border-b border-border bg-background px-(--page-gutter)">
            {/* Pulled back by its own padding, so the mark sits on the page margin. */}
            {showHomeLink && <HomeLink className="-mx-1" />}
            {searches ? <HeaderSearch narrow={narrow} open={searchOpen} onOpenChange={setSearchOpen} /> : null}
            {!searchTakesHeader && (
              <div className={cn("flex items-center gap-1", !(searches && narrow) && "ml-auto")}>
                <ThemeToggle />
                <AccountMenu onLogout={() => logout.mutate()} loggingOut={logout.isPending} />
              </div>
            )}
          </header>
          <div className="flex-1" data-bottom-nav={showBottomNav ? "" : undefined}>
            <main id="main-content" tabIndex={-1} className="outline-none">
              <Outlet />
            </main>
          </div>
          {showBottomNav && <BottomNav />}
        </div>
      </div>
    </TooltipProvider>
  );
}
