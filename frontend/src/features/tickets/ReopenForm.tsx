import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Textarea } from "@/components/ui/input";
import { formatDateTime } from "@/lib/format";
import { REOPEN_REASON_MAX_CHARS } from "@/lib/limits";

const REASON_REQUIRED = "Hãy nhập lý do mở lại ticket.";

interface ReopenFormProps {
  number: string;
  /** `reopen_until` of the ticket: after it the ticket closes itself. */
  until: string;
  onCancel: () => void;
  onReopened: () => void;
}

/** The requester asks IT to take a resolved ticket up again (FR-TKT-08); the reason is required. */
export function ReopenForm({ number, until, onCancel, onReopened }: ReopenFormProps) {
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState<string | null>(null);
  const [touched, setTouched] = useState(false);
  const field = useRef<HTMLTextAreaElement>(null);
  useEffect(() => field.current?.focus(), []);

  const reopen = useMutation({
    mutationFn: () => api.reopenMyTicket(number, reason.trim()),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.tickets });
      onReopened();
    },
  });

  const check = (): boolean => {
    const valid = reason.trim() !== "";
    setReasonError(valid ? null : REASON_REQUIRED);
    return valid;
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!check()) {
      field.current?.focus();
      return;
    }
    reopen.mutate();
  };

  return (
    <section aria-labelledby="reopen-heading" className="flex max-w-3xl flex-col gap-2 border-b border-border pb-4">
      <h2 id="reopen-heading" className="text-sm font-semibold">
        Mở lại ticket
      </h2>
      <form noValidate className="flex flex-col gap-2" onSubmit={submit}>
        <p className="text-muted-foreground">
          Nếu vấn đề vẫn chưa hết, hãy cho IT biết lý do. Bạn mở lại được đến{" "}
          <span className="tabular-nums">{formatDateTime(until)}</span>, sau đó ticket tự đóng.
        </p>
        <InlineError error={reopen.error} />
        <FormField label="Lý do mở lại" error={reasonError}>
          {(control) => (
            <Textarea
              {...control}
              ref={field}
              rows={3}
              value={reason}
              maxLength={REOPEN_REASON_MAX_CHARS}
              onChange={(event) => {
                setReason(event.target.value);
                setTouched(true);
                if (reasonError && event.target.value.trim() !== "") setReasonError(null);
              }}
              onBlur={() => touched && check()}
            />
          )}
        </FormField>
        <div className="flex items-center gap-2">
          <Button type="submit" loading={reopen.isPending}>
            Gửi yêu cầu mở lại
          </Button>
          <Button variant="ghost" onClick={onCancel}>
            Hủy
          </Button>
        </div>
      </form>
    </section>
  );
}
