import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { ApiError } from "@/api/client";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Textarea } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { REPLY_MAX_CHARS } from "@/lib/limits";
import { useUnsavedWarning } from "@/lib/useUnsavedWarning";

const REPLY_REQUIRED = "Hãy nhập nội dung trả lời.";

interface ReplyFormProps {
  number: string;
  /** `can_reply` of the ticket. */
  open: boolean;
  /** IT asked something and waits for the answer. */
  awaited: boolean;
}

/**
 * The requester answers IT on the ticket (FR-INT-08). When the ticket ends before the words are
 * sent, they stay on screen with the reason, so they can be copied.
 */
export function ReplyForm({ number, open, awaited }: ReplyFormProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [text, setText] = useState("");
  const [emptyError, setEmptyError] = useState<string | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const reload = () => queryClient.invalidateQueries({ queryKey: queryKeys.tickets });

  const reply = useMutation({
    mutationFn: () => api.replyMyTicket(number, text.trim()),
    onSuccess: async () => {
      setText("");
      toast.show({ message: `Đã gửi trả lời cho ticket ${number}.` });
      await reload();
    },
    onError: (error) => {
      if (error instanceof ApiError && error.code === "ticket_not_open") void reload();
    },
  });
  const ended = reply.error instanceof ApiError && reply.error.code === "ticket_not_open";
  useUnsavedWarning(open && text.trim() !== "");

  if (!open && !ended) return null;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (text.trim() === "") {
      setEmptyError(REPLY_REQUIRED);
      field.current?.focus();
      return;
    }
    reply.mutate();
  };

  return (
    <form aria-label="Trả lời IT" noValidate className="flex max-w-3xl flex-col gap-1" onSubmit={submit}>
      {open && awaited && <p className="font-medium">IT đang chờ bạn trả lời.</p>}
      <InlineError error={reply.error} />
      <FormField label="Trả lời" error={emptyError}>
        {(control) => (
          <Textarea
            {...control}
            ref={field}
            rows={3}
            value={text}
            readOnly={!open || reply.isPending}
            maxLength={REPLY_MAX_CHARS}
            onChange={(event) => {
              setText(event.target.value);
              setEmptyError(null);
            }}
          />
        )}
      </FormField>
      {open && (
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs text-muted-foreground tabular-nums">
            {text.length}/{REPLY_MAX_CHARS} ký tự
          </span>
          <Button type="submit" variant={awaited ? "primary" : "secondary"} loading={reply.isPending}>
            Gửi
          </Button>
        </div>
      )}
    </form>
  );
}
