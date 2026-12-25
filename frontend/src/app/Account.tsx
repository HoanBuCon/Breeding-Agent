import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, CircleUserRound, KeyRound, LogIn, LogOut, Palette, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { User } from "@/api/types";
import { ThemeOptions, ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tooltip } from "@/components/ui/tooltip";
import { useMe, useSignInMethod } from "@/features/auth/session";
import { roleLabel } from "@/lib/labels";
import { ROUTES } from "@/lib/routes";
import { cn } from "@/lib/utils";

function useLogout() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: api.logout,
    onSettled: () => {
      queryClient.clear();
      queryClient.setQueryData(queryKeys.me, null);
      navigate(ROUTES.login, { replace: true });
    },
  });
}

type Logout = ReturnType<typeof useLogout>;

function AccountItems({ me, logout, children }: { me: User; logout: Logout; children?: ReactNode }) {
  const { external } = useSignInMethod();
  const navigate = useNavigate();
  return (
    <>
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
      {children}
      <DropdownMenuSeparator />
      <DropdownMenuItem disabled={logout.isPending} onSelect={() => logout.mutate()}>
        <LogOut className="size-4" aria-hidden /> Đăng xuất
      </DropdownMenuItem>
    </>
  );
}

/** In the header of a phone and of the sign-in page. */
export function HeaderAccount() {
  const session = useMe();
  const logout = useLogout();
  const { pathname } = useLocation();
  const me = session.data;
  if (session.isPending) return null;
  if (!me) {
    if (pathname === ROUTES.login) return null;
    return (
      <Button asChild variant="ghost" size="sm">
        <Link to={ROUTES.login}>Đăng nhập</Link>
      </Button>
    );
  }
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="sm" aria-label={`Tài khoản ${me.full_name}`}>
          <CircleUserRound className="size-4" aria-hidden />
          <ChevronDown className="size-4" aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent>
        <AccountItems me={me} logout={logout} />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** Vietnamese names end with the given name: the first letter of the first and of the last word. */
function initials(fullName: string): string {
  const words = fullName.trim().split(/\s+/);
  const letters = words.length > 1 ? [words[0]!, words.at(-1)!] : words;
  return letters.map((word) => word.charAt(0).toLocaleUpperCase("vi")).join("");
}

/** At the foot of the sidebar: who is signed in, with the account actions and the theme in one menu. */
export function SidebarAccount({ collapsed }: { collapsed: boolean }) {
  const session = useMe();
  const logout = useLogout();
  const me = session.data;
  if (session.isPending) return null;
  if (!me) {
    const signIn = (
      <Button
        asChild
        variant="ghost"
        size={collapsed ? "icon" : "default"}
        className={cn(!collapsed && "flex-1 justify-start gap-2 px-2")}
      >
        <Link to={ROUTES.login} aria-label={collapsed ? "Đăng nhập" : undefined}>
          <LogIn className="size-4" aria-hidden /> {!collapsed && "Đăng nhập"}
        </Link>
      </Button>
    );
    return (
      <div className={cn("flex items-center gap-1 p-2", collapsed && "flex-col")}>
        {collapsed ? (
          <Tooltip content="Đăng nhập" side="right">
            {signIn}
          </Tooltip>
        ) : (
          signIn
        )}
        <ThemeToggle />
      </div>
    );
  }
  return (
    <div className="p-2">
      <DropdownMenu>
        <DropdownMenuTrigger
          aria-label={`Tài khoản ${me.full_name}`}
          className={cn(
            "flex w-full cursor-pointer items-center gap-2 rounded-md text-left hover:bg-accent data-[state=open]:bg-accent pointer-coarse:min-h-11",
            collapsed ? "justify-center" : "px-2 py-1",
          )}
        >
          <span
            aria-hidden
            className="inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-secondary text-xs font-medium"
          >
            {initials(me.full_name)}
          </span>
          {!collapsed && (
            <span className="min-w-0 flex-1">
              <span className="block truncate font-medium">{me.full_name}</span>
              <span className="block truncate text-xs text-muted-foreground">{roleLabel(me.role)}</span>
            </span>
          )}
        </DropdownMenuTrigger>
        <DropdownMenuContent side="top" align="start">
          <AccountItems me={me} logout={logout}>
            <DropdownMenuSub>
              <DropdownMenuSubTrigger>
                <Palette className="size-4" aria-hidden /> Giao diện
              </DropdownMenuSubTrigger>
              <DropdownMenuSubContent>
                <ThemeOptions />
              </DropdownMenuSubContent>
            </DropdownMenuSub>
          </AccountItems>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}
