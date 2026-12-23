import { useMutation, useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import { describeError } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import type { DeskTicket, User } from "@/api/types";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Select } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { useUnsavedWarning } from "@/lib/useUnsavedWarning";
import { canAssign, staffOptionLabel } from "./assignRules";

const CHOOSE_PERSON = "Hãy chọn nhân viên IT.";
const ALREADY_HOLDER = "Ticket đang do người này giữ. Hãy chọn người khác.";
const STAFF_STALE_MS = 60_000;

interface AssignFormProps {
  ticket: DeskTicket;
  me: Pick<User, "employee_code" | "role">;
  onDone: () => void;
}

/** Gives the ticket to a member of IT (the "Người xử lý" section); if the signed-in user may not, says who holds it and who can move it. */
export function AssignForm({ ticket, me, onDone }: AssignFormProps) {
  const number = ticket.number;
  const holder = ticket.assignee_name ?? "";
  const allowed = canAssign(ticket, me);
  const toast = useToast();
  const [chosen, setChosen] = useState("");
  const [error, setError] = useState<string | null>(null);
  const field = useRef<HTMLSelectElement>(null);
  const staff = useQuery({
    queryKey: queryKeys.deskStaff,
    queryFn: api.deskStaff,
    enabled: allowed,
    staleTime: STAFF_STALE_MS,
  });

  const assign = useMutation({
    mutationFn: (employeeCode: string) => api.deskAssign(number, employeeCode),
    onSuccess: (_result, employeeCode) => {
      const name = staff.data?.find((member) => member.code === employeeCode)?.name ?? employeeCode;
      toast.show({ message: `Đã giao ticket ${number} cho ${name}.` });
      setChosen("");
      onDone();
    },
  });

  useUnsavedWarning(chosen !== "");

  const submit = () => {
    const problem = chosen === "" ? CHOOSE_PERSON : chosen === ticket.assignee_code ? ALREADY_HOLDER : null;
    setError(problem);
    if (problem) field.current?.focus();
    else assign.mutate(chosen);
  };

  if (!allowed) {
    return (
      <p className="text-muted-foreground">
        Ticket đang do {holder} giữ. Chỉ {holder} hoặc quản trị IT giao lại được.
      </p>
    );
  }
  if (staff.isPending)
    return (
      <p role="status" className="text-muted-foreground">
        Đang tải danh sách nhân viên IT...
      </p>
    );
  if (staff.isError) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <p role="alert" className="text-destructive">
          Không tải được danh sách nhân viên IT. {describeError(staff.error)}
        </p>
        <Button variant="secondary" size="sm" onClick={() => void staff.refetch()}>
          Thử lại
        </Button>
      </div>
    );
  }

  return (
    <form
      aria-label="Giao ticket cho nhân viên IT"
      noValidate
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <InlineError error={assign.error} />
      <div className="flex items-end gap-2">
        <div className="min-w-0 flex-1">
          <FormField label="Giao cho" error={error} hideLabel>
            {(control) => (
              <Select
                {...control}
                ref={field}
                className="w-full"
                value={chosen}
                onChange={(e) => {
                  setChosen(e.target.value);
                  setError(null);
                }}
              >
                <option value="">Chọn nhân viên IT</option>
                {staff.data.map((member) => (
                  <option key={member.code} value={member.code}>
                    {staffOptionLabel(member, ticket.assignee_code, me.employee_code)}
                  </option>
                ))}
              </Select>
            )}
          </FormField>
        </div>
        <Button type="submit" variant="secondary" loading={assign.isPending}>
          Giao ticket
        </Button>
      </div>
    </form>
  );
}
