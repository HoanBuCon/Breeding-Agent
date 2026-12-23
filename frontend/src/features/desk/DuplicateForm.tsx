import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { TICKET_NUMBER_MAX_CHARS } from "@/lib/limits";
import { useUnsavedWarning } from "@/lib/useUnsavedWarning";

const PARENT_REQUIRED = "Hãy nhập số ticket gốc.";

/** FR-TKT-09: close this ticket as a duplicate of another one. It cannot be undone, so IT confirms. */
export function DuplicateForm({ number, onDone }: { number: string; onDone: () => void }) {
  const toast = useToast();
  const [parent, setParent] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  const wanted = parent.trim().toUpperCase();
  const link = useMutation({
    mutationFn: () => api.deskLinkDuplicate(number, wanted),
    onSuccess: () => {
      setParent("");
      toast.show({ message: `Đã đóng ticket ${number} vì trùng với ${wanted}.` });
      onDone();
    },
    onSettled: () => setConfirming(false),
  });

  useUnsavedWarning(wanted !== "");

  const submit = () => {
    if (wanted === "") {
      setError(PARENT_REQUIRED);
      field.current?.focus();
      return;
    }
    setConfirming(true);
  };

  return (
    <form
      aria-labelledby="duplicate-heading"
      noValidate
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <h3 id="duplicate-heading" className="sr-only">
        Đánh dấu trùng
      </h3>
      <InlineError error={link.error} />
      <FormField label="Số ticket gốc" error={error}>
        {(control) => (
          <Input
            {...control}
            ref={field}
            className="w-full"
            value={parent}
            maxLength={TICKET_NUMBER_MAX_CHARS}
            onChange={(event) => {
              setParent(event.target.value);
              setError(null);
            }}
          />
        )}
      </FormField>
      <div>
        <Button type="submit" variant="secondary" loading={link.isPending}>
          Đánh dấu trùng
        </Button>
      </div>
      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title={`Đóng ${number} vì trùng với ${wanted}?`}
        description={`Ticket ${number} chuyển sang đã hủy và không mở lại được. Yêu cầu phần mềm, thiết bị đi kèm (nếu có) cũng bị hủy. Người yêu cầu được biết ticket trùng với một yêu cầu khác.`}
        confirmLabel="Đóng vì trùng"
        cancelLabel="Quay lại"
        tone="destructive"
        pending={link.isPending}
        onConfirm={() => link.mutate()}
      />
    </form>
  );
}
