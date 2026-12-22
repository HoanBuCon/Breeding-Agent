import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState } from "react";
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

function consequence(hasDevice: boolean, reset: boolean): string {
  if (reset) {
    return "Mật khẩu cũ hết hiệu lực. Mật khẩu tạm được gửi tới thiết bị đã đăng ký của người này.";
  }
  const kept = "Đăng nhập bằng mật khẩu hiện tại, nên ai biết mật khẩu này cũng có thể đăng nhập trước họ.";
  return hasDevice ? kept : `Chưa có thiết bị đã đăng ký để nhận mật khẩu tạm. ${kept}`;
}

/** FR-ACC-03: the admin states how the person was identified before the hold is lifted. */
export function ReleaseHoldDialog({ account, onClose, onReleased }: ReleaseHoldDialogProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [note, setNote] = useState("");
  const [noteError, setNoteError] = useState<string | null>(null);
  const [reset, setReset] = useState(account.has_device);
  const consequenceId = useId();
  const field = useRef<HTMLTextAreaElement>(null);
  const release = useMutation({
    mutationFn: () => api.releaseSecurityHold(account.employee_code, note.trim(), reset),
    onSuccess: () => {
      const sent = reset ? " Mật khẩu tạm đã gửi tới thiết bị đã đăng ký." : "";
      toast.show({ message: `Đã mở khóa tài khoản ${account.employee_code}.${sent}` });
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
      description={`Chỉ mở khóa sau khi đã xác minh đúng ${account.full_name}. Các phiên đăng nhập cũ bị đóng, và phải đổi mật khẩu ở lần đăng nhập kế tiếp. Thao tác được ghi vào nhật ký kiểm toán.`}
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
      <div className="flex flex-col gap-1">
        <label className="flex items-center gap-2 font-medium">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={reset}
            disabled={!account.has_device}
            aria-describedby={consequenceId}
            onChange={(event) => setReset(event.target.checked)}
          />
          Đặt lại mật khẩu
        </label>
        <p id={consequenceId} className="text-muted-foreground">
          {consequence(account.has_device, reset)}
        </p>
      </div>
    </ConfirmDialog>
  );
}
