import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/api/endpoints";
import type { DeskTicket, Priority } from "@/api/types";
import { PANEL_SECTION } from "@/components/RecordLayout";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Input, Select } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { PRIORITIES, PRIORITY_LABEL } from "@/lib/labels";
import { NOTE_MAX_CHARS } from "@/lib/limits";
import { useUnsavedWarning } from "@/lib/useUnsavedWarning";

/** Confirms the priority of a new ticket, or changes it. */
export function TriageForm({ ticket, onDone }: { ticket: DeskTicket; onDone: () => void }) {
  const number = ticket.number;
  const toast = useToast();
  const [priority, setPriority] = useState<Priority>(ticket.priority);
  const [triageNote, setTriageNote] = useState("");
  const triage = useMutation({
    mutationFn: () => api.deskTriage(number, priority, triageNote.trim() || undefined),
    onSuccess: () => {
      setTriageNote("");
      toast.show({ message: `Đã xác nhận ưu tiên ${priority} cho ticket ${number}.` });
      onDone();
    },
  });
  useUnsavedWarning(triageNote.trim() !== "" || priority !== ticket.priority);

  return (
    <form
      aria-labelledby="triage-heading"
      noValidate
      className={PANEL_SECTION}
      onSubmit={(event) => {
        event.preventDefault();
        triage.mutate();
      }}
    >
      <h3 id="triage-heading" tabIndex={-1} className="text-cell font-semibold outline-none">
        Phân loại và xác nhận ưu tiên
      </h3>
      <p className="text-muted-foreground">
        Ưu tiên đề xuất: {ticket.priority}. Giữ nguyên hoặc chọn mức khác rồi xác nhận.
      </p>
      <InlineError error={triage.error} />
      <FormField label="Ưu tiên">
        {(control) => (
          <Select
            {...control}
            className="w-full"
            value={priority}
            onChange={(e) => setPriority(e.target.value as Priority)}
          >
            {PRIORITIES.map((value) => (
              <option key={value} value={value}>
                {value} - {PRIORITY_LABEL[value]}
              </option>
            ))}
          </Select>
        )}
      </FormField>
      <FormField label="Ghi chú phân loại" optional>
        {(control) => (
          <Input
            {...control}
            value={triageNote}
            maxLength={NOTE_MAX_CHARS}
            onChange={(e) => setTriageNote(e.target.value)}
          />
        )}
      </FormField>
      <div>
        <Button type="submit" variant="secondary" loading={triage.isPending}>
          Xác nhận ưu tiên {priority}
        </Button>
      </div>
    </form>
  );
}
