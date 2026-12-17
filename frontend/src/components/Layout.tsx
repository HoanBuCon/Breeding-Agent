import { useMutation, useQueryClient } from "@tanstack/react-query";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { Button } from "@/components/ui/button";
import { ME_KEY, useMe } from "@/features/auth/session";
import { cn } from "@/lib/utils";

const linkClass = ({ isActive }: { isActive: boolean }) =>
  cn("rounded-md px-3 py-1.5 text-sm hover:bg-muted", isActive && "bg-muted font-medium");

export function Layout() {
  const me = useMe().data;
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const logout = useMutation({
    mutationFn: api.logout,
    onSettled: () => {
      queryClient.clear();
      queryClient.setQueryData(ME_KEY, null);
      navigate("/login", { replace: true });
    },
  });

  return (
    <>
      <header className="sticky top-0 z-10 flex h-14 items-center gap-2 border-b border-border bg-card px-4">
        <span className="mr-4 font-semibold">IT Helpdesk</span>
        <nav aria-label="Chính" className="flex flex-1 items-center gap-1">
          <NavLink to="/chat" className={linkClass}>Chat</NavLink>
          {me && (
            <>
              <NavLink to="/tickets" className={linkClass}>Ticket của tôi</NavLink>
              <NavLink to="/approvals" className={linkClass}>
                Phê duyệt
                {me.pending_approvals > 0 && (
                  <span
                    aria-label={`${me.pending_approvals} yêu cầu chờ duyệt`}
                    className="ml-1.5 rounded-full bg-destructive px-1.5 py-0.5 text-xs text-white"
                  >
                    {me.pending_approvals}
                  </span>
                )}
              </NavLink>
              {me.is_it_staff && <NavLink to="/desk" className={linkClass}>Cổng IT</NavLink>}
            </>
          )}
        </nav>
        {me ? (
          <div className="flex items-center gap-3 text-sm">
            <span>{me.full_name} <span className="text-muted-foreground">({me.employee_code})</span></span>
            <NavLink to="/change-password" className={linkClass}>Đổi mật khẩu</NavLink>
            <Button variant="outline" size="sm" disabled={logout.isPending} onClick={() => logout.mutate()}>
              Đăng xuất
            </Button>
          </div>
        ) : (
          <NavLink to="/login" className={linkClass}>Đăng nhập</NavLink>
        )}
      </header>
      <Outlet />
    </>
  );
}
