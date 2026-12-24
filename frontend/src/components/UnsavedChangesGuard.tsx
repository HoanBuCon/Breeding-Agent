import { useQueryClient } from "@tanstack/react-query";
import { useBlocker } from "react-router-dom";
import { queryKeys } from "@/api/queryKeys";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { hasUnsavedInput } from "@/lib/useUnsavedWarning";

/** Asks before a page with unsent input is left from inside the app. Mounted once, under the data router. */
export function UnsavedChangesGuard() {
  const queryClient = useQueryClient();
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      hasUnsavedInput() &&
      currentLocation.pathname !== nextLocation.pathname &&
      // A session that expired or was logged out has nothing to stay for.
      queryClient.getQueryData(queryKeys.me) !== null,
  );

  return (
    <ConfirmDialog
      open={blocker.state === "blocked"}
      onOpenChange={(open) => {
        if (!open) blocker.reset?.();
      }}
      title="Rời trang này?"
      description="Nội dung bạn đã nhập chưa được gửi và sẽ mất."
      confirmLabel="Rời trang"
      cancelLabel="Ở lại"
      tone="destructive"
      onConfirm={() => blocker.proceed?.()}
    />
  );
}
