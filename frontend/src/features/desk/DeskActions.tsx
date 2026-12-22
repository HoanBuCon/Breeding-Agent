import { useMutation, type UseMutationResult } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import type { DeskTicket, Priority, TicketAction, TicketStatus } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { FormField } from "@/components/ui/form-field";
import { Input, Select, Textarea } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { useMe } from "@/features/auth/session";
import { PRIORITIES, PRIORITY_LABEL, statusLabel } from "@/lib/format";
import { NOTE_MAX_CHARS } from "@/lib/limits";
import { useUnsavedWarning } from "@/lib/useUnsavedWarning";
import { AssignForm } from "./AssignForm";
import { DuplicateForm } from "./DuplicateForm";
import { GroupForm } from "./GroupForm";
import { canAssign } from "./assignRules";

const ENDED_STATUSES = ["closed", "rejected", "cancelled"];
const NOTE_REQUIRED = "Hãy nhập nội dung ghi chú nội bộ.";

interface IrreversibleMove {
  title: (number: string) => string;
  confirmLabel: string;
  consequence: string;
}

// Nothing leaves these statuses (TRANSITIONS in services/tickets.py), so IT confirms first (UI_DESIGN 7.3).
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
}

/** Each section is a form, so Enter submits; a button is blocked only while its request runs (UI_DESIGN 7.3). */
export function DeskActions({ ticket, claim, onDone }: DeskActionsProps) {
  const number = ticket.number;
  const toast = useToast();
  const me = useMe().data;
  const [priority, setPriority] = useState<Priority>(ticket.priority);
  const [triageNote, setTriageNote] = useState("");
  const [chosenStatus, setChosenStatus] = useState<TicketStatus | null>(null);
  const [statusNote, setStatusNote] = useState("");
  const [noteText, setNoteText] = useState("");
  const [noteError, setNoteError] = useState<string | null>(null);
  const [noteTouched, setNoteTouched] = useState(false);
  const [confirmingStatus, setConfirmingStatus] = useState(false);
  const noteField = useRef<HTMLTextAreaElement>(null);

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
  const addNote = useMutation({
    mutationFn: () => api.deskAddNote(number, noteText.trim()),
    onSuccess: () => {
      setNoteText("");
      toast.show({ message: `Đã thêm ghi chú nội bộ vào ticket ${number}.` });
      onDone();
    },
  });

  const checkNote = (): boolean => {
    const valid = noteText.trim() !== "";
    setNoteError(valid ? null : NOTE_REQUIRED);
    return valid;
  };
  const submitNote = () => {
    if (!checkNote()) {
      noteField.current?.focus();
      return;
    }
    addNote.mutate();
  };

  const irreversible = status && IRREVERSIBLE_MOVES[status];
  const submitStatus = () => {
    if (irreversible) setConfirmingStatus(true);
    else if (status) changeStatus.mutate(status);
  };

  const isNew = ticket.status === "new";
  // A new ticket leaves only by triage (the form above) or by being cancelled.
  const statusTitle = isNew ? "Hủy ticket" : "Đổi trạng thái";
  const locked = ticket.status === "pending_approval";
  const finished = ENDED_STATUSES.includes(ticket.status);
  // Only what a form on screen still holds; the assign, group and duplicate forms report their own.
  const triageUnsent = isNew && (triageNote.trim() !== "" || priority !== ticket.priority);
  const statusNoteUnsent = !finished && !locked && status !== undefined && statusNote.trim() !== "";
  useUnsavedWarning(triageUnsent || statusNoteUnsent || noteText.trim() !== "");

  return (
    <Card>
      <CardHeader><CardTitle>Thao tác</CardTitle></CardHeader>
      <CardContent className="flex flex-col gap-6">
        {finished ? (
          <p className="text-muted-foreground">Ticket đã kết thúc nên không nhận hay đổi trạng thái được nữa; vẫn thêm được ghi chú nội bộ.</p>
        ) : (
          <section aria-labelledby="claim-heading" className="flex flex-col gap-2">
            <h3 id="claim-heading" className="font-semibold">Người xử lý</h3>
            <p className="text-muted-foreground">Hiện tại: {ticket.assignee_name ?? "chưa có người nhận"}.</p>
            <InlineError error={claim.error} />
            {ticket.assignee_code === null && (
              <div>
                <Button variant="outline" loading={claim.isPending} onClick={() => claim.mutate()}>Nhận ticket này</Button>
              </div>
            )}
            {me && <AssignForm ticket={ticket} me={me} onDone={onDone} />}
          </section>
        )}

        {!finished && ticket.status !== "resolved" && me && canAssign(ticket, me) && (
          <GroupForm ticket={ticket} onDone={onDone} />
        )}

        {isNew && (
          <form aria-labelledby="triage-heading" noValidate className="flex flex-col gap-3" onSubmit={(event) => { event.preventDefault(); triage.mutate(); }}>
            <h3 id="triage-heading" tabIndex={-1} className="font-semibold outline-none">Phân loại và xác nhận ưu tiên</h3>
            <p className="text-muted-foreground">
              Ưu tiên đề xuất: {ticket.priority}. Giữ nguyên hoặc chọn mức khác rồi xác nhận.
            </p>
            <InlineError error={triage.error} />
            <FormField label="Ưu tiên">
              {(control) => (
                <Select {...control} className="w-48" value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
                  {PRIORITIES.map((value) => <option key={value} value={value}>{value} - {PRIORITY_LABEL[value]}</option>)}
                </Select>
              )}
            </FormField>
            <FormField label="Ghi chú phân loại" optional>
              {(control) => <Input {...control} value={triageNote} maxLength={NOTE_MAX_CHARS} onChange={(e) => setTriageNote(e.target.value)} />}
            </FormField>
            <div><Button type="submit" variant="outline" loading={triage.isPending}>Xác nhận ưu tiên {priority}</Button></div>
          </form>
        )}

        {!finished && (locked || status) && (
          <form aria-labelledby="status-heading" noValidate className="flex flex-col gap-3" onSubmit={(event) => { event.preventDefault(); submitStatus(); }}>
            <h3 id="status-heading" tabIndex={-1} className="font-semibold outline-none">{statusTitle}</h3>
            {locked ? (
              <p className="text-muted-foreground">Ticket đang chờ phê duyệt; chỉ kết quả phê duyệt mới chuyển được.</p>
            ) : (
              <>
                <InlineError error={changeStatus.error} />
                {isNew ? (
                  <p className="text-muted-foreground">Dùng khi người yêu cầu không còn cần hỗ trợ. Ticket trùng thì dùng mục Đánh dấu trùng.</p>
                ) : (
                  <FormField label="Trạng thái mới">
                    {(control) => (
                      <Select {...control} className="w-60" value={status} onChange={(e) => setChosenStatus(e.target.value as TicketStatus)}>
                        {ticket.next_statuses.map((value) => <option key={value} value={value}>{statusLabel(value)}</option>)}
                      </Select>
                    )}
                  </FormField>
                )}
                <FormField label={isNew ? "Lý do hủy" : "Ghi chú đổi trạng thái"} optional>
                  {(control) => <Input {...control} value={statusNote} maxLength={NOTE_MAX_CHARS} onChange={(e) => setStatusNote(e.target.value)} />}
                </FormField>
                <div><Button type="submit" variant="outline" loading={changeStatus.isPending}>{isNew ? "Hủy ticket" : "Cập nhật trạng thái"}</Button></div>
              </>
            )}
          </form>
        )}

        {ticket.next_statuses.includes("cancelled") && ticket.duplicate_numbers.length === 0 && (
          <DuplicateForm number={number} onDone={onDone} />
        )}

        <form aria-labelledby="note-heading" noValidate className="flex flex-col gap-3" onSubmit={(event) => { event.preventDefault(); submitNote(); }}>
          <h3 id="note-heading" className="font-semibold">Ghi chú nội bộ</h3>
          <p className="text-muted-foreground">Người yêu cầu không nhìn thấy ghi chú này.</p>
          <InlineError error={addNote.error} />
          <FormField label="Nội dung ghi chú" error={noteError}>
            {(control) => (
              <Textarea
                {...control}
                ref={noteField}
                rows={3}
                value={noteText}
                maxLength={NOTE_MAX_CHARS}
                onChange={(e) => {
                  setNoteText(e.target.value);
                  setNoteTouched(true);
                  if (noteError && e.target.value.trim() !== "") setNoteError(null);
                }}
                onBlur={() => noteTouched && checkNote()}
              />
            )}
          </FormField>
          <div><Button type="submit" variant="outline" loading={addNote.isPending}>Thêm ghi chú nội bộ</Button></div>
        </form>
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
              <blockquote className="whitespace-pre-wrap break-words rounded-md border border-border bg-muted p-3">{statusNote.trim()}</blockquote>
            )}
          </ConfirmDialog>
        )}
      </CardContent>
    </Card>
  );
}
