import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Textarea } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { NOTE_MAX_CHARS } from "@/lib/limits";
import { useUnsavedWarning } from "@/lib/useUnsavedWarning";

const NOTE_REQUIRED = "Hãy nhập nội dung ghi chú nội bộ.";

/** Writes an internal note into the history it sits on top of. */
export function NoteForm({ number, onDone }: { number: string; onDone: () => void }) {
  const toast = useToast();
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [touched, setTouched] = useState(false);
  const field = useRef<HTMLTextAreaElement>(null);

  const add = useMutation({
    mutationFn: () => api.deskAddNote(number, text.trim()),
    onSuccess: () => {
      setText("");
      toast.show({ message: `Đã thêm ghi chú nội bộ vào ticket ${number}.` });
      onDone();
    },
  });

  useUnsavedWarning(text.trim() !== "");

  const check = (): boolean => {
    const valid = text.trim() !== "";
    setError(valid ? null : NOTE_REQUIRED);
    return valid;
  };
  const submit = () => {
    if (!check()) {
      field.current?.focus();
      return;
    }
    add.mutate();
  };

  return (
    <form
      aria-label="Ghi chú nội bộ"
      noValidate
      className="flex flex-col gap-1"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <InlineError error={add.error} />
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <FormField label="Nội dung ghi chú" error={error} hideLabel>
            {(control) => (
              <Textarea
                {...control}
                ref={field}
                rows={text ? 3 : 1}
                placeholder="Ghi chú nội bộ, người yêu cầu không nhìn thấy"
                value={text}
                maxLength={NOTE_MAX_CHARS}
                onChange={(e) => {
                  setText(e.target.value);
                  setTouched(true);
                  if (error && e.target.value.trim() !== "") setError(null);
                }}
                onBlur={() => touched && check()}
              />
            )}
          </FormField>
        </div>
        <Button type="submit" variant="secondary" aria-label="Thêm ghi chú nội bộ" loading={add.isPending}>
          Thêm ghi chú
        </Button>
      </div>
    </form>
  );
}
