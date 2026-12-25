import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { HeaderAccount } from "@/app/Account";
import { HomeLink } from "@/components/BrandMark";
import { BottomNav, Sidebar } from "@/app/Sidebar";
import { ThemeToggle } from "@/components/ThemeToggle";
import { HeaderSearch } from "@/components/TicketSearch";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useMe } from "@/features/auth/session";
import { pageTitle } from "@/lib/pageTitle";
import { ROUTES } from "@/lib/routes";
import { COMPACT_QUERY, NARROW_QUERY, useMediaQuery } from "@/lib/useMediaQuery";

const SIDEBAR_STORAGE_KEY = "sidebar-collapsed";

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export function Layout() {
  const { pathname } = useLocation();
  const me = useMe();
  const narrow = useMediaQuery(NARROW_QUERY);
  const compact = useMediaQuery(COMPACT_QUERY);
  const [collapsedWide, setCollapsedWide] = useState(readCollapsed);
  // On a tablet the menu is opened for one choice: the page it leads to mounts a new frame (`App`
  // keys it by address), with the menu closed again.
  const [openOnTablet, setOpenOnTablet] = useState(false);
  const collapsed = compact ? !openOnTablet : collapsedWide;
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
          {/* With a sidebar, everything of the frame is in it and the page starts at the top edge. */}
          {!showSidebar && (
            <header className="sticky top-0 z-20 flex h-(--header-height) shrink-0 items-center gap-2 border-b border-border bg-background px-(--page-gutter)">
              {/* Pulled back by its own padding, so the mark sits on the page margin. */}
              {!searchTakesHeader && <HomeLink className="-mx-1" />}
              {searches && <HeaderSearch open={searchOpen} onOpenChange={setSearchOpen} />}
              {!searchTakesHeader && (
                <div className={searches ? "flex items-center gap-1" : "ml-auto flex items-center gap-1"}>
                  <ThemeToggle />
                  <HeaderAccount />
                </div>
              )}
            </header>
          )}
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
