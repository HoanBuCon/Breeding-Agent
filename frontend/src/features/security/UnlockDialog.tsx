import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { LockedAccount, UnlockedAccount } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { InlineError } from "@/components/States";
import { FormField } from "@/components/ui/form-field";
import { Checkbox, Textarea } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { VERIFICATION_NOTE_MAX_CHARS } from "@/lib/limits";

const NOTE_REQUIRED = "Hãy ghi cách bạn đã xác minh đúng người này.";

const AFTER_HOLD = "Các phiên đăng nhập cũ bị đóng, và phải đổi mật khẩu ở lần đăng nhập kế tiếp. ";

interface UnlockDialogProps {
  account: LockedAccount;
  onClose: () => void;
  onUnlocked: () => void;
}

function consequence(hasDevice: boolean, reset: boolean): string {
  if (reset) {
    return "Mật khẩu cũ hết hiệu lực. Mật khẩu tạm được gửi tới thiết bị đã đăng ký của người này.";
  }
  const kept = "Đăng nhập bằng mật khẩu hiện tại, nên ai biết mật khẩu này cũng có thể đăng nhập trước họ.";
  return hasDevice ? kept : `Chưa có thiết bị đã đăng ký để nhận mật khẩu tạm. ${kept}`;
}

/** Only a confirmed unlock may say it is done. */
function unlockMessage(done: UnlockedAccount, reset: boolean): string {
  const account = `tài khoản ${done.employee_code}`;
  switch (done.status) {
    case "pending":
      return `Đã ghi nhận yêu cầu mở khóa ${account}, chưa mở xong. Hệ thống sẽ tự làm tiếp.`;
    case "failed":
      return `Chưa mở khóa được ${account}. Bộ phận IT đã nhận ticket ${done.ticket_number}.`;
    case "manual":
      return `Chưa mở khóa ${account}: tài khoản đặc quyền, phải làm tay theo ticket ${done.ticket_number}.`;
    default: {
      const sent = reset ? " Mật khẩu tạm đã gửi tới thiết bị đã đăng ký." : "";
      return `Đã mở khóa ${account}.${sent}`;
    }
  }
}

/** FR-ACC-03, FR-AUTH-02: the admin states how the person was identified before the account is opened. */
export function UnlockDialog({ account, onClose, onUnlocked }: UnlockDialogProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [note, setNote] = useState("");
  const [noteError, setNoteError] = useState<string | null>(null);
  const held = account.lock_reason === "security_hold";
  // Someone who only mistyped keeps the password; after a hold it may be known to others.
  const [reset, setReset] = useState(held && account.has_device);
  const consequenceId = useId();
  const field = useRef<HTMLTextAreaElement>(null);
  const unlock = useMutation({
    mutationFn: () => api.unlockAccount(account.employee_code, note.trim(), reset),
    onSuccess: (done) => {
      toast.show({ message: unlockMessage(done, reset) });
      onUnlocked();
    },
    // Also after a refusal: someone else may have released it, and the list must say so.
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.lockedAccounts }),
  });

  const confirm = () => {
    if (note.trim() === "") {
      setNoteError(NOTE_REQUIRED);
      field.current?.focus();
      return;
    }
    unlock.mutate();
  };

  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Mở khóa tài khoản ${account.employee_code}?`}
      description={`Chỉ mở khóa sau khi đã xác minh đúng ${account.full_name}. ${held ? AFTER_HOLD : ""}Thao tác được ghi vào nhật ký kiểm toán.`}
      confirmLabel="Mở khóa tài khoản"
      pending={unlock.isPending}
      onConfirm={confirm}
    >
      <InlineError error={unlock.error} />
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
          <Checkbox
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
