import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import type { DeskTicket, DeviceVerification } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { InlineError } from "@/components/States";
import { FormField } from "@/components/ui/form-field";
import { Input, Select, Textarea } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { PHONE_MAX_CHARS, VERIFICATION_NOTE_MAX_CHARS } from "@/lib/limits";
import { phoneProblem } from "@/lib/phone";

const VERIFICATION_LABEL: Record<DeviceVerification, string> = {
  call_back_extension: "Gọi lại số máy lẻ trong danh bạ",
  manager_confirmation: "Quản lý trực tiếp xác nhận",
  in_person: "Gặp trực tiếp",
};
const METHOD_REQUIRED = "Hãy chọn cách đã xác minh.";
const NOTE_REQUIRED = "Hãy ghi lại việc xác minh.";

interface ChangeDeviceDialogProps {
  ticket: DeskTicket;
  onClose: () => void;
  onChanged: () => void;
}

/** BR-17: the admin checks who is asking outside the system (URD 3.6) and says how. */
export function ChangeDeviceDialog({ ticket, onClose, onChanged }: ChangeDeviceDialogProps) {
  const toast = useToast();
  const [phone, setPhone] = useState("");
  const [method, setMethod] = useState<DeviceVerification | "">("");
  const [note, setNote] = useState("");
  const [errors, setErrors] = useState<{ phone?: string; method?: string; note?: string }>({});
  const phoneField = useRef<HTMLInputElement>(null);
  const methodField = useRef<HTMLSelectElement>(null);
  const noteField = useRef<HTMLTextAreaElement>(null);
  const change = useMutation({
    mutationFn: (verification: DeviceVerification) =>
      api.changeDevice(ticket.number, phone.trim(), verification, note.trim()),
    onSuccess: () => {
      toast.show({ message: `Đã đổi thiết bị nhận mã xác minh. Ticket ${ticket.number} vẫn đang mở.` });
      onChanged();
      onClose();
    },
  });

  const confirm = () => {
    const problem = phoneProblem(phone);
    const found = {
      phone: problem ?? undefined,
      method: method ? undefined : METHOD_REQUIRED,
      note: note.trim() ? undefined : NOTE_REQUIRED,
    };
    setErrors(found);
    if (found.phone) phoneField.current?.focus();
    else if (found.method) methodField.current?.focus();
    else if (found.note) noteField.current?.focus();
    else if (method) change.mutate(method);
  };

  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Đổi thiết bị của ${ticket.requester_code}?`}
      description={`Chỉ đổi sau khi đã xác minh đúng ${ticket.requester_name}. Thiết bị cũ ngừng nhận mã, mã đang chờ bị hủy. Số điện thoại không được ghi vào ticket hay nhật ký.`}
      confirmLabel="Đổi thiết bị"
      pending={change.isPending}
      onConfirm={confirm}
    >
      <InlineError error={change.error} />
      <FormField label="Số điện thoại mới" error={errors.phone}>
        {(control) => (
          <Input
            {...control}
            ref={phoneField}
            type="tel"
            inputMode="tel"
            autoComplete="off"
            maxLength={PHONE_MAX_CHARS}
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
          />
        )}
      </FormField>
      <FormField label="Cách đã xác minh" error={errors.method}>
        {(control) => (
          <Select
            {...control}
            ref={methodField}
            value={method}
            onChange={(event) => setMethod(event.target.value as DeviceVerification | "")}
          >
            <option value="">Chọn cách xác minh</option>
            {Object.entries(VERIFICATION_LABEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        )}
      </FormField>
      <FormField label="Ghi chú xác minh" error={errors.note}>
        {(control) => (
          <Textarea
            {...control}
            ref={noteField}
            rows={3}
            maxLength={VERIFICATION_NOTE_MAX_CHARS}
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
        )}
      </FormField>
    </ConfirmDialog>
  );
}
