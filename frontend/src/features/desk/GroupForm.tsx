import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import type { DeskTicket } from "@/api/types";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Input, Select } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { useUnsavedWarning } from "@/lib/useUnsavedWarning";
import { GROUP_LABEL, groupLabel } from "@/lib/labels";
import { GROUP_REASON_MAX_CHARS } from "@/lib/limits";

const REASON_REQUIRED = "Hãy ghi lý do chuyển nhóm.";

type Group = DeskTicket["assigned_group"];

/** Hands the ticket to another group (L1 to L2 or IT admin); nobody holds it afterwards. */
export function GroupForm({ ticket, onDone }: { ticket: DeskTicket; onDone: () => void }) {
  const number = ticket.number;
  const toast = useToast();
  const others = (Object.keys(GROUP_LABEL) as Group[]).filter((group) => group !== ticket.assigned_group);
  const [chosen, setChosen] = useState<Group | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);
  const group = others.find((value) => value === chosen) ?? others[0]!;

  const change = useMutation({
    mutationFn: () => api.deskChangeGroup(number, group, reason.trim()),
    onSuccess: () => {
      setReason("");
      toast.show({ message: `Đã chuyển ticket ${number} sang nhóm ${groupLabel(group)}.` });
      onDone();
    },
  });

  useUnsavedWarning(reason.trim() !== "");

  const submit = () => {
    if (reason.trim() === "") {
      setError(REASON_REQUIRED);
      field.current?.focus();
      return;
    }
    change.mutate();
  };

  return (
    <form
      aria-labelledby="group-heading"
      noValidate
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <h3 id="group-heading" className="sr-only">
        Chuyển nhóm xử lý
      </h3>
      <p className="text-muted-foreground">
        Nhóm hiện tại: {groupLabel(ticket.assigned_group)}. Chuyển nhóm thì ticket chưa có người nhận.
      </p>
      <InlineError error={change.error} />
      <FormField label="Nhóm mới">
        {(control) => (
          <Select
            {...control}
            className="w-full"
            value={group}
            onChange={(event) => setChosen(event.target.value as Group)}
          >
            {others.map((value) => (
              <option key={value} value={value}>
                {groupLabel(value)}
              </option>
            ))}
          </Select>
        )}
      </FormField>
      <FormField label="Lý do chuyển nhóm" error={error}>
        {(control) => (
          <Input
            {...control}
            ref={field}
            value={reason}
            maxLength={GROUP_REASON_MAX_CHARS}
            onChange={(event) => {
              setReason(event.target.value);
              setError(null);
            }}
          />
        )}
      </FormField>
      <div>
        <Button type="submit" variant="secondary" loading={change.isPending}>
          Chuyển nhóm
        </Button>
      </div>
    </form>
  );
}
