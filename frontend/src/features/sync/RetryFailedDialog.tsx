import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { InlineError } from "@/components/States";
import { useToast } from "@/components/ui/toast";

interface RetryFailedDialogProps {
  failed: number;
  onClose: () => void;
}

export function RetryFailedDialog({ failed, onClose }: RetryFailedDialogProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const retry = useMutation({
    mutationFn: api.retryFailedSync,
    onSuccess: ({ retried }) => {
      toast.show({ message: `Đã xếp ${retried} ticket lỗi để thử lại ở lần chạy sau.` });
      onClose();
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.sync }),
  });
  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title="Thử lại tất cả ticket lỗi?"
      description={`${failed} ticket lỗi sẽ được đồng bộ lại ở lần chạy sau. Ticket xung đột không nằm trong số này, phải thử lại từng ticket.`}
      confirmLabel={`Thử lại ${failed} ticket`}
      pending={retry.isPending}
      onConfirm={() => retry.mutate()}
    >
      <InlineError error={retry.error} />
    </ConfirmDialog>
  );
}
