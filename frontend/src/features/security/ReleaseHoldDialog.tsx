import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import type { SecurityHold } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { InlineError } from "@/components/States";
import { FormField } from "@/components/ui/form-field";
import { Textarea } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { VERIFICATION_NOTE_MAX_CHARS } from "@/lib/limits";

const NOTE_REQUIRED = "Hãy ghi cách bạn đã xác minh đúng người này.";

interface ReleaseHoldDialogProps {
  account: SecurityHold;
  onClose: () => void;
  onReleased: () => void;
}

/** FR-ACC-03: the admin states how the person was identified before the hold is lifted. */
export function ReleaseHoldDialog({ account, onClose, onReleased }: ReleaseHoldDialogProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [note, setNote] = useState("");
  const [noteError, setNoteError] = useState<string | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const release = useMutation({
    mutationFn: () => api.releaseSecurityHold(account.employee_code, note.trim()),
    onSuccess: () => {
      toast.show({ message: `Đã mở khóa tài khoản ${account.employee_code}.` });
      onReleased();
    },
    // Also after a refusal: someone else may have released it, and the list must say so.
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["security-holds"] }),
  });

  const confirm = () => {
    if (note.trim() === "") {
      setNoteError(NOTE_REQUIRED);
      field.current?.focus();
      return;
    }
    release.mutate();
  };

  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Mở khóa tài khoản ${account.employee_code}?`}
      description={`${account.full_name} sẽ đăng nhập lại được bằng mật khẩu hiện tại và phải đổi mật khẩu ngay sau đó. Chỉ mở khóa sau khi đã xác minh đúng người. Thao tác được ghi vào nhật ký kiểm toán.`}
      confirmLabel="Mở khóa tài khoản"
      pending={release.isPending}
      onConfirm={confirm}
    >
      <InlineError error={release.error} />
      <FormField label="Cách đã xác minh danh tính" error={noteError}>
        {(control) => (
          <Textarea
            {...control}
            ref={field}
            rows={3}
            value={note}
            maxLength={VERIFICATION_NOTE_MAX_CHARS}
            placeholder="Ví dụ: gọi số nội bộ đã đăng ký, đối chiếu thẻ nhân viên"
            onChange={(event) => {
              setNote(event.target.value);
              if (event.target.value.trim() !== "") setNoteError(null);
            }}
          />
        )}
      </FormField>
    </ConfirmDialog>
  );
}
