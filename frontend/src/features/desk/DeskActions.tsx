import { useMutation, type UseMutationResult } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { useState, type ReactNode } from "react";
import { api } from "@/api/endpoints";
import type { DeskTicket, Priority, TicketAction, TicketStatus } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { PANEL_SECTION } from "@/components/Shared";
import { FormField } from "@/components/ui/form-field";
import { Input, Select } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { useMe } from "@/features/auth/session";
import { PRIORITIES, PRIORITY_LABEL, statusLabel } from "@/lib/format";
import { NOTE_MAX_CHARS } from "@/lib/limits";
import { useUnsavedWarning } from "@/lib/useUnsavedWarning";
import { AssignForm } from "./AssignForm";
import { DuplicateForm } from "./DuplicateForm";
import { GroupForm } from "./GroupForm";
import { canAssign } from "./assignRules";
import { nextDeskAction } from "./nextAction";

const ENDED_STATUSES = ["closed", "rejected", "cancelled"];

interface IrreversibleMove {
  title: (number: string) => string;
  confirmLabel: string;
  consequence: string;
}

// Nothing leaves these statuses (TRANSITIONS in services/tickets/transitions.py), so IT confirms first (UI_DESIGN 5.4).
const IRREVERSIBLE_MOVES: Partial<Record<TicketStatus, IrreversibleMove>> = {
  closed: {
    title: (number) => `Đóng ticket ${number}?`,
    confirmLabel: "Đóng ticket",
    consequence: "Ticket đã đóng không mở lại được. Nếu vấn đề vẫn còn, người yêu cầu phải tạo ticket mới.",
  },
  cancelled: {
    title: (number) => `Hủy ticket ${number}?`,
    confirmLabel: "Hủy ticket",
    consequence: "Ticket đã hủy không mở lại được. Nếu vẫn cần hỗ trợ, người yêu cầu phải tạo ticket mới.",
  },
};

interface DeskActionsProps {
  ticket: DeskTicket;
  /** Shared with the primary action of the header, so both show one state. */
  claim: UseMutationResult<TicketAction, Error, void>;
  onDone: () => void;
  /** The read-only properties, shown between the everyday actions and the rare ones. */
  properties: ReactNode;
}

/**
 * The side panel of a ticket, in the order IT uses it: the next move, who holds the ticket, what the
 * ticket is, then the rare moves folded away. Each section is a form, so Enter submits; a button is
 * blocked only while its request runs.
 */
export function DeskActions({ ticket, claim, onDone, properties }: DeskActionsProps) {
  const number = ticket.number;
  const toast = useToast();
  const me = useMe().data;
  const [priority, setPriority] = useState<Priority>(ticket.priority);
  const [triageNote, setTriageNote] = useState("");
  const [chosenStatus, setChosenStatus] = useState<TicketStatus | null>(null);
  const [statusNote, setStatusNote] = useState("");
  const [confirmingStatus, setConfirmingStatus] = useState(false);

  // The server says which moves the ticket can make; a choice it can no longer make falls back to the first.
  const status = ticket.next_statuses.find((value) => value === chosenStatus) ?? ticket.next_statuses[0];

  const triage = useMutation({
    mutationFn: () => api.deskTriage(number, priority, triageNote.trim() || undefined),
    onSuccess: () => {
      setTriageNote("");
      toast.show({ message: `Đã xác nhận ưu tiên ${priority} cho ticket ${number}.` });
      onDone();
    },
  });
  const changeStatus = useMutation({
    mutationFn: (to: TicketStatus) => api.deskChangeStatus(number, to, statusNote.trim() || undefined),
    onSuccess: (_result, to) => {
      setStatusNote("");
      toast.show({ message: `Đã chuyển ticket ${number} sang trạng thái ${statusLabel(to).toLowerCase()}.` });
      onDone();
    },
    onSettled: () => setConfirmingStatus(false),
  });
  const irreversible = status && IRREVERSIBLE_MOVES[status];
  const submitStatus = () => {
    if (irreversible) setConfirmingStatus(true);
    else if (status) changeStatus.mutate(status);
  };

  const isNew = ticket.status === "new";
  // A new ticket leaves only by triage (the form above) or by being cancelled.
  const statusTitle = isNew ? "Hủy ticket" : "Đổi trạng thái";
  const locked = ticket.status === "pending_approval";
  // With no step in the header, moving the status is what comes next.
  const statusIsNext = !isNew && nextDeskAction(ticket) === null;
  const finished = ENDED_STATUSES.includes(ticket.status);
  // Only what a form on screen still holds; the assign, group and duplicate forms report their own.
  const triageUnsent = isNew && (triageNote.trim() !== "" || priority !== ticket.priority);
  const statusNoteUnsent = !finished && !locked && status !== undefined && statusNote.trim() !== "";
  useUnsavedWarning(triageUnsent || statusNoteUnsent);

  return (
    <>
      <h2 className="sr-only">Thao tác</h2>
      {isNew && (
        <form aria-labelledby="triage-heading" noValidate className={PANEL_SECTION} onSubmit={(event) => { event.preventDefault(); triage.mutate(); }}>
          <h3 id="triage-heading" tabIndex={-1} className="text-cell font-semibold outline-none">Phân loại và xác nhận ưu tiên</h3>
          <p className="text-muted-foreground">
            Ưu tiên đề xuất: {ticket.priority}. Giữ nguyên hoặc chọn mức khác rồi xác nhận.
          </p>
          <InlineError error={triage.error} />
          <FormField label="Ưu tiên">
            {(control) => (
              <Select {...control} className="w-full" value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
                {PRIORITIES.map((value) => <option key={value} value={value}>{value} - {PRIORITY_LABEL[value]}</option>)}
              </Select>
            )}
          </FormField>
          <FormField label="Ghi chú phân loại" optional>
            {(control) => <Input {...control} value={triageNote} maxLength={NOTE_MAX_CHARS} onChange={(e) => setTriageNote(e.target.value)} />}
          </FormField>
          <div><Button type="submit" variant="secondary" loading={triage.isPending}>Xác nhận ưu tiên {priority}</Button></div>
        </form>
      )}

      {!finished && (locked || status) && (
        <form aria-labelledby="status-heading" noValidate className={PANEL_SECTION} onSubmit={(event) => { event.preventDefault(); submitStatus(); }}>
          <h3 id="status-heading" tabIndex={-1} className="text-cell font-semibold outline-none">{statusTitle}</h3>
          {locked ? (
            <p className="text-muted-foreground">Ticket đang chờ phê duyệt; chỉ kết quả phê duyệt mới chuyển được.</p>
          ) : (
            <>
              <InlineError error={changeStatus.error} />
              {isNew && <p className="text-muted-foreground">Dùng khi người yêu cầu không còn cần hỗ trợ. Ticket trùng thì dùng mục Đánh dấu trùng.</p>}
              {!isNew && (
                <div className="flex items-end gap-2">
                  <div className="min-w-0 flex-1">
                    <FormField label="Trạng thái mới" hideLabel>
                      {(control) => (
                        <Select {...control} className="w-full" value={status} onChange={(e) => setChosenStatus(e.target.value as TicketStatus)}>
                          {ticket.next_statuses.map((value) => <option key={value} value={value}>{statusLabel(value)}</option>)}
                        </Select>
                      )}
                    </FormField>
                  </div>
                  <Button type="submit" variant={statusIsNext ? "primary" : "secondary"} aria-label="Cập nhật trạng thái" loading={changeStatus.isPending}>Cập nhật</Button>
                </div>
              )}
              <FormField label={isNew ? "Lý do hủy" : "Ghi chú đổi trạng thái"} optional hideLabel>
                {(control) => <Input {...control} value={statusNote} maxLength={NOTE_MAX_CHARS} placeholder={isNew ? "Lý do hủy (tùy chọn)" : "Ghi chú đổi trạng thái (tùy chọn)"} onChange={(e) => setStatusNote(e.target.value)} />}
              </FormField>
              {isNew && <div><Button type="submit" variant="secondary" loading={changeStatus.isPending}>Hủy ticket</Button></div>}
            </>
          )}
        </form>
      )}

      {finished ? (
        <p className={`${PANEL_SECTION} text-muted-foreground`}>Ticket đã kết thúc nên không nhận hay đổi trạng thái được nữa; vẫn thêm được ghi chú nội bộ.</p>
      ) : (
        <section aria-labelledby="claim-heading" className={PANEL_SECTION}>
          <div className="flex min-h-7 flex-wrap items-center justify-between gap-2">
            <h3 id="claim-heading" className="text-cell font-semibold">Người xử lý</h3>
            {ticket.assignee_code === null && (
              <Button variant="secondary" size="sm" loading={claim.isPending} onClick={() => claim.mutate()}>Nhận ticket này</Button>
            )}
          </div>
          <InlineError error={claim.error} />
          {me && <AssignForm ticket={ticket} me={me} onDone={onDone} />}
        </section>
      )}

      <section className={PANEL_SECTION} aria-label="Thuộc tính">
        {properties}
      </section>
      {!finished && ticket.status !== "resolved" && me && canAssign(ticket, me) && (
        <Disclosure title="Chuyển nhóm xử lý">
          <GroupForm ticket={ticket} onDone={onDone} />
        </Disclosure>
      )}

      {ticket.next_statuses.includes("cancelled") && ticket.duplicate_numbers.length === 0 && (
        <Disclosure title="Đánh dấu trùng">
          <DuplicateForm number={number} onDone={onDone} />
        </Disclosure>
      )}

      {irreversible && (
        <ConfirmDialog
          open={confirmingStatus}
          onOpenChange={setConfirmingStatus}
          title={irreversible.title(number)}
          description={irreversible.consequence}
          confirmLabel={irreversible.confirmLabel}
          cancelLabel="Quay lại"
          tone="destructive"
          pending={changeStatus.isPending}
          onConfirm={() => status && changeStatus.mutate(status)}
        >
          {statusNote.trim() !== "" && (
            <blockquote className="whitespace-pre-wrap break-words rounded-md bg-muted p-2">{statusNote.trim()}</blockquote>
          )}
        </ConfirmDialog>
      )}
    </>
  );
}

function Disclosure({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="group border-b border-border last:border-b-0">
      <summary className="flex min-h-8 cursor-pointer items-center justify-between gap-2 px-(--page-gutter) text-cell font-medium hover:bg-accent pointer-coarse:min-h-11">
        {title}
        <ChevronRight className="size-4 shrink-0 text-muted-foreground group-open:rotate-90" aria-hidden />
      </summary>
      <div className="px-(--page-gutter) pt-1 pb-3">{children}</div>
    </details>
  );
}
