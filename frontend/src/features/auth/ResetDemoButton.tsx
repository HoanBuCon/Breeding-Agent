import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/api/endpoints";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";

/** Puts the database of `make try` back as it was first built. */
export function ResetDemoButton() {
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const toast = useToast();
  const reset = useMutation({
    mutationFn: api.resetDemo,
    onSuccess: () => {
      toast.show({ message: "Đã đặt lại dữ liệu demo." });
      setOpen(false);
    },
    onSettled: () => queryClient.invalidateQueries(),
  });
  return (
    <>
      <Button size="row" variant="secondary" onClick={() => setOpen(true)}>
        Đặt lại dữ liệu demo
      </Button>
      <ConfirmDialog
        open={open}
        onOpenChange={(next) => {
          setOpen(next);
          if (!next) reset.reset();
        }}
        title="Đặt lại dữ liệu demo?"
        description="Mọi hội thoại, ticket, phê duyệt và thay đổi tài khoản bạn đã tạo sẽ mất, dữ liệu mẫu trở về như ban đầu. Không hoàn tác được. Có thể mất khoảng một phút."
        confirmLabel="Đặt lại dữ liệu"
        tone="destructive"
        pending={reset.isPending}
        onConfirm={() => reset.mutate()}
      >
        <InlineError error={reset.error} />
      </ConfirmDialog>
    </>
  );
}
