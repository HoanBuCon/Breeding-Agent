import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { api } from "@/api/endpoints";
import { ApiError, onApiSignal } from "@/api/client";
import type { User } from "@/api/types";
import { ErrorState, RestrictedState, Loading } from "@/components/States";

export const ME_KEY = ["me"] as const;
const PENDING_APPROVALS_REFRESH_MS = 30_000;

/** The signed-in user, or null for a visitor. Other errors stay errors. */
export function useMe() {
  return useQuery<User | null>({
    queryKey: ME_KEY,
    queryFn: async () => {
      try {
        return await api.me();
      } catch (error) {
        if (error instanceof ApiError && error.kind === "unauthorized") return null;
        throw error;
      }
    },
    staleTime: 10_000,
    refetchInterval: PENDING_APPROVALS_REFRESH_MS,
    retry: false,
  });
}

/** Turns "401 anywhere" and "password change required anywhere" into a session change. */
export function SessionWatcher({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  useEffect(
    () =>
      onApiSignal((signal) => {
        if (signal === "unauthorized") {
          queryClient.setQueryData(ME_KEY, null);
          queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== ME_KEY[0] });
        } else {
          void queryClient.invalidateQueries({ queryKey: ME_KEY });
        }
      }),
    [queryClient],
  );
  return children;
}

export const CHANGE_PASSWORD_PATH = "/change-password";

export function RequireUser({ children }: { children: ReactNode }) {
  const me = useMe();
  const location = useLocation();
  if (me.isPending) return <Loading />;
  if (me.isError) return <ErrorState error={me.error} onRetry={() => void me.refetch()} />;
  if (me.data === null) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (me.data.must_change_password && location.pathname !== CHANGE_PASSWORD_PATH) {
    return <Navigate to={CHANGE_PASSWORD_PATH} replace />;
  }
  return children;
}

interface RoleGateProps {
  allowed: (user: User | null | undefined) => boolean;
  title: string;
  hint: string;
  children: ReactNode;
}

function RoleGate({ allowed, title, hint, children }: RoleGateProps) {
  const me = useMe();
  if (me.isPending) return <Loading />;
  if (!allowed(me.data)) {
    return (
      <div className="mx-auto max-w-2xl p-4">
        <RestrictedState title={title} hint={hint} backTo={{ to: "/chat", label: "Quay lại chat" }} />
      </div>
    );
  }
  return children;
}

/** Hides the IT desk from everyone else; the server enforces the same rule (SEC-03). */
export function RequireIt({ children }: { children: ReactNode }) {
  return (
    <RoleGate
      allowed={(user) => Boolean(user?.is_it_staff)}
      title="Khu vực này chỉ dành cho nhân viên IT."
      hint="Nếu cần quyền truy cập, hãy nhờ trợ lý chuyển yêu cầu cho kỹ thuật viên."
    >
      {children}
    </RoleGate>
  );
}

export const IT_ADMIN_ROLE = "it_admin";

/** The audit log is for the IT admin alone (SRS 2.2); the server enforces it too. */
export function RequireItAdmin({ children }: { children: ReactNode }) {
  return (
    <RoleGate
      allowed={(user) => user?.role === IT_ADMIN_ROLE}
      title="Khu vực này chỉ dành cho quản trị IT."
      hint="Nhật ký kiểm toán chỉ quản trị IT xem được. Nếu cần tra cứu, hãy nhờ quản trị IT."
    >
      {children}
    </RoleGate>
  );
}
