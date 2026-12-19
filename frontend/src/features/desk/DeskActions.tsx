import { useMutation, type UseMutationResult } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import type { DeskTicket, Priority, TicketAction, TicketStatus } from "@/api/types";
import { Field } from "@/components/Shared";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";
import { PRIORITIES, PRIORITY_LABEL, STATUSES, statusLabel } from "@/lib/format";
import { NOTE_MAX_CHARS } from "@/lib/limits";

// The server refuses these two moves anyway (HO-007): new goes through triage, and only an
// approval takes a ticket out of pending_approval. Offering them would only produce errors.
const STATUS_CHOICES = STATUSES.filter((s) => s !== "new" && s !== "triaged" && s !== "pending_approval");
const ENDED_STATUSES = ["closed", "rejected", "cancelled"];
const NOTE_REQUIRED = "Hãy nhập nội dung ghi chú nội bộ.";

interface DeskActionsProps {
  ticket: DeskTicket;
  /** Shared with the primary action of the header, so both show one state. */
  claim: UseMutationResult<TicketAction, Error, void>;
  onDone: () => void;
}

/** Each section is a form, so Enter submits; a button is blocked only while its request runs (UI_DESIGN 7.3). */
export function DeskActions({ ticket, claim, onDone }: DeskActionsProps) {
  const number = ticket.number;
  const [priority, setPriority] = useState<Priority>(ticket.priority);
  const [triageNote, setTriageNote] = useState("");
  const [status, setStatus] = useState<TicketStatus>("in_progress");
  const [statusNote, setStatusNote] = useState("");
  const [noteText, setNoteText] = useState("");
  const [noteError, setNoteError] = useState<string | null>(null);
  const [noteTouched, setNoteTouched] = useState(false);
  const noteField = useRef<HTMLTextAreaElement>(null);

  const triage = useMutation({
    mutationFn: () => api.deskTriage(number, priority, triageNote.trim() || undefined),
    onSuccess: () => { setTriageNote(""); onDone(); },
  });
  const changeStatus = useMutation({
    mutationFn: () => api.deskChangeStatus(number, status, statusNote.trim() || undefined),
    onSuccess: () => { setStatusNote(""); onDone(); },
  });
  const addNote = useMutation({
    mutationFn: () => api.deskAddNote(number, noteText.trim()),
    onSuccess: () => { setNoteText(""); onDone(); },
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

  const isNew = ticket.status === "new";
  const locked = ticket.status === "pending_approval";
  const finished = ENDED_STATUSES.includes(ticket.status);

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
            <div>
              <Button variant="secondary" loading={claim.isPending} onClick={() => claim.mutate()}>Nhận ticket này</Button>
            </div>
          </section>
        )}

        {isNew && (
          <form aria-labelledby="triage-heading" noValidate className="flex flex-col gap-3" onSubmit={(event) => { event.preventDefault(); triage.mutate(); }}>
            <h3 id="triage-heading" tabIndex={-1} className="font-semibold outline-none">Phân loại và xác nhận ưu tiên</h3>
            <p className="text-muted-foreground">
              Ưu tiên đề xuất: {ticket.priority}. Giữ nguyên hoặc chọn mức khác rồi xác nhận.
            </p>
            <InlineError error={triage.error} />
            <Field label="Ưu tiên">
              {(control) => (
                <Select {...control} className="w-48" value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
                  {PRIORITIES.map((value) => <option key={value} value={value}>{value} - {PRIORITY_LABEL[value]}</option>)}
                </Select>
              )}
            </Field>
            <Field label="Ghi chú phân loại" optional>
              {(control) => <Input {...control} value={triageNote} maxLength={NOTE_MAX_CHARS} onChange={(e) => setTriageNote(e.target.value)} />}
            </Field>
            <div><Button type="submit" variant="secondary" loading={triage.isPending}>Xác nhận ưu tiên {priority}</Button></div>
          </form>
        )}

        {!isNew && !finished && (
          <form aria-labelledby="status-heading" noValidate className="flex flex-col gap-3" onSubmit={(event) => { event.preventDefault(); changeStatus.mutate(); }}>
            <h3 id="status-heading" tabIndex={-1} className="font-semibold outline-none">Đổi trạng thái</h3>
            {locked ? (
              <p className="text-muted-foreground">Ticket đang chờ phê duyệt; chỉ kết quả phê duyệt mới chuyển được.</p>
            ) : (
              <>
                <InlineError error={changeStatus.error} />
                <Field label="Trạng thái mới">
                  {(control) => (
                    <Select {...control} className="w-60" value={status} onChange={(e) => setStatus(e.target.value as TicketStatus)}>
                      {STATUS_CHOICES.map((value) => <option key={value} value={value}>{statusLabel(value)}</option>)}
                    </Select>
                  )}
                </Field>
                <Field label="Ghi chú đổi trạng thái" optional>
                  {(control) => <Input {...control} value={statusNote} maxLength={NOTE_MAX_CHARS} onChange={(e) => setStatusNote(e.target.value)} />}
                </Field>
                <div><Button type="submit" variant="secondary" loading={changeStatus.isPending}>Cập nhật trạng thái</Button></div>
              </>
            )}
          </form>
        )}

        <form aria-labelledby="note-heading" noValidate className="flex flex-col gap-3" onSubmit={(event) => { event.preventDefault(); submitNote(); }}>
          <h3 id="note-heading" className="font-semibold">Ghi chú nội bộ</h3>
          <p className="text-muted-foreground">Người yêu cầu không nhìn thấy ghi chú này.</p>
          <InlineError error={addNote.error} />
          <Field label="Nội dung ghi chú" error={noteError}>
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
          </Field>
          <div><Button type="submit" variant="outline" loading={addNote.isPending}>Thêm ghi chú nội bộ</Button></div>
        </form>
      </CardContent>
    </Card>
  );
}
