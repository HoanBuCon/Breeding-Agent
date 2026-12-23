import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { InlineError } from "@/components/States";
import { useToast } from "@/components/ui/toast";

/** The requester gives up a ticket nobody works on yet (FR-TKT-02); it cannot be undone. */
export function CancelTicketDialog({ number, onClose }: { number: string; onClose: () => void }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const cancel = useMutation({
    mutationFn: () => api.cancelMyTicket(number),
    onSuccess: () => {
      toast.show({ message: `Đã hủy ticket ${number}.` });
      onClose();
    },
    // Also after a refusal: IT may have taken the ticket meanwhile, and the page must show it.
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.tickets }),
  });
  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Hủy ticket ${number}?`}
      description="IT sẽ không xử lý ticket này nữa. Yêu cầu phê duyệt hoặc yêu cầu phần mềm, thiết bị đi kèm (nếu có) cũng bị hủy. Không hoàn tác được; nếu cần lại, bạn phải tạo yêu cầu mới."
      confirmLabel={`Hủy ticket ${number}`}
      cancelLabel="Không hủy"
      tone="destructive"
      pending={cancel.isPending}
      onConfirm={() => cancel.mutate()}
    >
      <InlineError error={cancel.error} />
    </ConfirmDialog>
  );
}
