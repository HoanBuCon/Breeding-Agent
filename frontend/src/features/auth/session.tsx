import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { api } from "@/api/endpoints";
import { ApiError, onApiSignal } from "@/api/client";
import type { User } from "@/api/types";
import { ErrorBox, Loading } from "@/components/States";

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
  if (me.isError) return <ErrorBox error={me.error} onRetry={() => void me.refetch()} />;
  if (me.data === null) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (me.data.must_change_password && location.pathname !== CHANGE_PASSWORD_PATH) {
    return <Navigate to={CHANGE_PASSWORD_PATH} replace />;
  }
  return children;
}

/** Hides the IT desk from everyone else; the server enforces the same rule (SEC-03). */
export function RequireIt({ children }: { children: ReactNode }) {
  const me = useMe();
  if (me.isPending) return <Loading />;
  if (!me.data?.is_it_staff) {
    return (
      <div role="alert" className="m-6 rounded-md border border-border bg-card p-6 text-sm">
        Khu vực này chỉ dành cho nhân viên IT.
      </div>
    );
  }
  return children;
}
