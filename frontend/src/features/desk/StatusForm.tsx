import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/api/endpoints";
import type { DeskTicket, TicketStatus } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { PANEL_SECTION } from "@/components/RecordLayout";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Input, Select } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { statusLabel } from "@/lib/labels";
import { NOTE_MAX_CHARS } from "@/lib/limits";
import { ENDED_STATUSES } from "@/lib/ticketStatus";
import { useUnsavedWarning } from "@/lib/useUnsavedWarning";
import { nextDeskAction } from "./nextAction";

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

/** Moves the ticket to another status. It renders nothing for a ticket that ended, but stays mounted so the note survives a refresh. */
export function StatusForm({ ticket, onDone }: { ticket: DeskTicket; onDone: () => void }) {
  const number = ticket.number;
  const toast = useToast();
  const [chosenStatus, setChosenStatus] = useState<TicketStatus | null>(null);
  const [statusNote, setStatusNote] = useState("");
  const [confirmingStatus, setConfirmingStatus] = useState(false);

  // The server says which moves the ticket can make; a choice it can no longer make falls back to the first.
  const status = ticket.next_statuses.find((value) => value === chosenStatus) ?? ticket.next_statuses[0];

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
  useUnsavedWarning(!finished && !locked && status !== undefined && statusNote.trim() !== "");

  return (
    <>
      {!finished && (locked || status) && (
        <form
          aria-labelledby="status-heading"
          noValidate
          className={PANEL_SECTION}
          onSubmit={(event) => {
            event.preventDefault();
            submitStatus();
          }}
        >
          <h3 id="status-heading" tabIndex={-1} className="text-cell font-semibold outline-none">
            {statusTitle}
          </h3>
          {locked ? (
            <p className="text-muted-foreground">Ticket đang chờ phê duyệt; chỉ kết quả phê duyệt mới chuyển được.</p>
          ) : (
            <>
              <InlineError error={changeStatus.error} />
              {isNew && (
                <p className="text-muted-foreground">
                  Dùng khi người yêu cầu không còn cần hỗ trợ. Ticket trùng thì dùng mục Đánh dấu trùng.
                </p>
              )}
              {!isNew && (
                <div className="flex items-end gap-2">
                  <div className="min-w-0 flex-1">
                    <FormField label="Trạng thái mới" hideLabel>
                      {(control) => (
                        <Select
                          {...control}
                          className="w-full"
                          value={status}
                          onChange={(e) => setChosenStatus(e.target.value as TicketStatus)}
                        >
                          {ticket.next_statuses.map((value) => (
                            <option key={value} value={value}>
                              {statusLabel(value)}
                            </option>
                          ))}
                        </Select>
                      )}
                    </FormField>
                  </div>
                  <Button
                    type="submit"
                    variant={statusIsNext ? "primary" : "secondary"}
                    aria-label="Cập nhật trạng thái"
                    loading={changeStatus.isPending}
                  >
                    Cập nhật
                  </Button>
                </div>
              )}
              <FormField label={isNew ? "Lý do hủy" : "Ghi chú đổi trạng thái"} optional hideLabel>
                {(control) => (
                  <Input
                    {...control}
                    value={statusNote}
                    maxLength={NOTE_MAX_CHARS}
                    placeholder={isNew ? "Lý do hủy (tùy chọn)" : "Ghi chú đổi trạng thái (tùy chọn)"}
                    onChange={(e) => setStatusNote(e.target.value)}
                  />
                )}
              </FormField>
              {isNew && (
                <div>
                  <Button type="submit" variant="secondary" loading={changeStatus.isPending}>
                    Hủy ticket
                  </Button>
                </div>
              )}
            </>
          )}
        </form>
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
            <blockquote className="whitespace-pre-wrap break-words rounded-md bg-muted p-2">
              {statusNote.trim()}
            </blockquote>
          )}
        </ConfirmDialog>
      )}
    </>
  );
}
