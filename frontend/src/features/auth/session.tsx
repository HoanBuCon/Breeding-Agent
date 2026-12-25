import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { api } from "@/api/endpoints";
import { ApiError, onApiSignal } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import type { User } from "@/api/types";
import { ErrorState, RestrictedState, Loading } from "@/components/States";
import { ROUTES } from "@/lib/routes";

const PENDING_APPROVALS_REFRESH_MS = 30_000;

/** The signed-in user, or null for a visitor. Other errors stay errors. */
export function useMe() {
  return useQuery<User | null>({
    queryKey: queryKeys.me,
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

/**
 * How people sign in here (fixed while the server runs). `external` is true when another system
 * holds the passwords: there is then no password form and no password change in this application.
 * `canResetDemo` is true on the server of `make try` alone.
 */
export function useSignInMethod() {
  const health = useQuery({ queryKey: queryKeys.health, queryFn: api.health, retry: false, staleTime: Infinity });
  return {
    isPending: health.isPending,
    external: health.data?.external_sign_in === true,
    demoMode: health.data?.demo_mode === true,
    canResetDemo: health.data?.demo_reset === true,
  };
}

/** Turns "401 anywhere" and "password change required anywhere" into a session change. */
export function SessionWatcher({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  useEffect(
    () =>
      onApiSignal((signal) => {
        if (signal === "unauthorized") {
          queryClient.setQueryData(queryKeys.me, null);
          queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== queryKeys.me[0] });
        } else {
          void queryClient.invalidateQueries({ queryKey: queryKeys.me });
        }
      }),
    [queryClient],
  );
  return children;
}

export function RequireUser({ children }: { children: ReactNode }) {
  const me = useMe();
  const location = useLocation();
  if (me.isPending) return <Loading />;
  if (me.isError) return <ErrorState error={me.error} onRetry={() => void me.refetch()} />;
  if (me.data === null) {
    return <Navigate to={ROUTES.login} replace state={{ from: location.pathname }} />;
  }
  if (me.data.must_change_password && location.pathname !== ROUTES.changePassword) {
    return <Navigate to={ROUTES.changePassword} replace />;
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
      <div className="mx-auto max-w-2xl px-4">
        <RestrictedState title={title} hint={hint} backTo={{ to: ROUTES.chat, label: "Quay lại chat" }} />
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

/** Pages of the IT admin alone (SRS 2.2); the server enforces it too. `hint` says what is behind the door. */
export function RequireItAdmin({ hint, children }: { hint: string; children: ReactNode }) {
  return (
    <RoleGate
      allowed={(user) => user?.role === IT_ADMIN_ROLE}
      title="Khu vực này chỉ dành cho quản trị IT."
      hint={hint}
    >
      {children}
    </RoleGate>
  );
}
