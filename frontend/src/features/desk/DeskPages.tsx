import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import type { DeskFilter } from "@/api/endpoints";
import type { AssignedGroup, DeskTicket, Priority, TicketStatus } from "@/api/types";
import { AiSummary, EventList, PageShell } from "@/components/Shared";
import { Empty, ErrorBox, InlineError, Loading } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";
import { formatDateTime, GROUP_LABEL, PRIORITIES, STATUSES, statusLabel, statusTone } from "@/lib/format";
import { useSearchParam } from "@/lib/useSearchParam";

const PAGE_SIZE = 25;
const GROUPS = Object.keys(GROUP_LABEL) as AssignedGroup[];
// The server refuses these two moves anyway (HO-007): new goes through triage, and only an
// approval takes a ticket out of pending_approval. Offering them would only produce errors.
const STATUS_CHOICES = STATUSES.filter((s) => s !== "new" && s !== "triaged" && s !== "pending_approval");

export function DeskQueuePage() {
  const [status, setStatus] = useSearchParam("status");
  const [priority, setPriority] = useSearchParam("priority");
  const [group, setGroup] = useSearchParam("group");
  const [page, setPage] = useState(0);

  const filter: DeskFilter = {
    status: status ? [status as TicketStatus] : undefined,
    priority: (priority || undefined) as Priority | undefined,
    group: (group || undefined) as AssignedGroup | undefined,
    limit: PAGE_SIZE,
    offset: page * PAGE_SIZE,
  };
  const queue = useQuery({ queryKey: ["desk", "queue", filter], queryFn: () => api.deskQueue(filter), refetchInterval: 20_000 });
  const change = (set: (value: string) => void) => (value: string) => {
    setPage(0);
    set(value);
  };
  const total = queue.data?.total ?? 0;

  return (
    <PageShell title="Hàng đợi IT">
      <div className="mb-3 flex flex-wrap gap-3 text-sm">
        <label className="flex items-center gap-2">
          Trạng thái
          <Select className="w-44" value={status} onChange={(e) => change(setStatus)(e.target.value)}>
            <option value="">Tất cả</option>
            {STATUSES.map((value) => (
              <option key={value} value={value}>{statusLabel(value)}</option>
            ))}
          </Select>
        </label>
        <label className="flex items-center gap-2">
          Ưu tiên
          <Select className="w-28" value={priority} onChange={(e) => change(setPriority)(e.target.value)}>
            <option value="">Tất cả</option>
            {PRIORITIES.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </Select>
        </label>
        <label className="flex items-center gap-2">
          Nhóm
          <Select className="w-36" value={group} onChange={(e) => change(setGroup)(e.target.value)}>
            <option value="">Tất cả</option>
            {GROUPS.map((value) => (
              <option key={value} value={value}>{GROUP_LABEL[value]}</option>
            ))}
          </Select>
        </label>
      </div>
      {queue.isPending && <Loading />}
      {queue.isError && <ErrorBox error={queue.error} onRetry={() => void queue.refetch()} />}
      {queue.data?.items.length === 0 && <Empty>Hàng đợi trống với bộ lọc này.</Empty>}
      {queue.data && queue.data.items.length > 0 && (
        <Card>
          <ul>
            {queue.data.items.map((ticket) => (
              <li key={ticket.number} className="border-b border-border last:border-b-0">
                <Link to={`/desk/${ticket.number}`} className="flex flex-wrap items-center gap-3 p-3 hover:bg-muted">
                  <span className="w-28 font-mono text-sm">{ticket.number}</span>
                  <span className="min-w-0 flex-1 truncate text-sm">{ticket.subject}</span>
                  <Badge tone={statusTone(ticket.status)}>{statusLabel(ticket.status)}</Badge>
                  <Badge>{ticket.priority}</Badge>
                  <Badge>{GROUP_LABEL[ticket.assigned_group] ?? ticket.assigned_group}</Badge>
                  {ticket.sla_breached && <Badge tone="danger">Quá hạn SLA</Badge>}
                  <span className="w-28 truncate text-xs text-muted-foreground">{ticket.assignee_name ?? "Chưa nhận"}</span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {total > PAGE_SIZE && (
        <div className="mt-3 flex items-center gap-3 text-sm">
          <Button variant="outline" size="sm" disabled={page === 0} onClick={() => setPage(page - 1)}>Trước</Button>
          <span>Trang {page + 1} / {Math.ceil(total / PAGE_SIZE)} ({total} ticket)</span>
          <Button variant="outline" size="sm" disabled={(page + 1) * PAGE_SIZE >= total} onClick={() => setPage(page + 1)}>Sau</Button>
        </div>
      )}
    </PageShell>
  );
}

export function DeskTicketPage() {
  const { number = "" } = useParams();
  const queryClient = useQueryClient();
  const detail = useQuery({ queryKey: ["desk", "ticket", number], queryFn: () => api.deskTicket(number) });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["desk"] });
  };
  const ticket = detail.data;

  return (
    <PageShell title={`Ticket ${number}`} back={{ to: "/desk", label: "Hàng đợi" }}>
      {detail.isPending && <Loading />}
      {detail.isError && <ErrorBox error={detail.error} onRetry={() => void detail.refetch()} />}
      {ticket && (
        <div className="space-y-4">
          <Card>
            <CardHeader className="flex flex-wrap items-center gap-2">
              <CardTitle className="flex-1">{ticket.subject}</CardTitle>
              <Badge tone={statusTone(ticket.status)}>{statusLabel(ticket.status)}</Badge>
              <Badge>{ticket.priority}</Badge>
              {!ticket.priority_confirmed && <Badge tone="warning">Ưu tiên chưa xác nhận</Badge>}
              {ticket.sla_breached && <Badge tone="danger">Quá hạn SLA</Badge>}
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <p className="whitespace-pre-wrap">{ticket.description}</p>
              <dl className="grid grid-cols-[10rem_1fr] gap-2">
                <dt className="text-muted-foreground">Người yêu cầu</dt>
                <dd>{ticket.requester_name ?? "(chưa xác định)"} {ticket.requester_code && `(${ticket.requester_code})`}</dd>
                <dt className="text-muted-foreground">Mức xác minh</dt>
                <dd>{ticket.requester_verification}</dd>
                <dt className="text-muted-foreground">Phân loại</dt>
                <dd>{ticket.category} / {ticket.subcategory} · tác động {ticket.impact} · khẩn {ticket.urgency}</dd>
                <dt className="text-muted-foreground">Nhóm, người nhận</dt>
                <dd>{GROUP_LABEL[ticket.assigned_group] ?? ticket.assigned_group} · {ticket.assignee_name ?? "chưa nhận"}</dd>
                <dt className="text-muted-foreground">Hạn phản hồi / xử lý</dt>
                <dd>{formatDateTime(ticket.sla_response_due)} / {formatDateTime(ticket.sla_resolve_due)}</dd>
                <dt className="text-muted-foreground">Kênh</dt>
                <dd>{ticket.channel}</dd>
              </dl>
              <AiSummary text={ticket.agent_summary} label={ticket.agent_summary_label} />
            </CardContent>
          </Card>
          <DeskActions ticket={ticket} onDone={refresh} />
          <Card>
            <CardHeader><CardTitle>Lịch sử và ghi chú nội bộ</CardTitle></CardHeader>
            <CardContent><EventList events={ticket.events} /></CardContent>
          </Card>
        </div>
      )}
    </PageShell>
  );
}

function DeskActions({ ticket, onDone }: { ticket: DeskTicket; onDone: () => void }) {
  const number = ticket.number;
  const [priority, setPriority] = useState<Priority>(ticket.priority as Priority);
  const [triageNote, setTriageNote] = useState("");
  const [status, setStatus] = useState<TicketStatus>("in_progress");
  const [statusNote, setStatusNote] = useState("");
  const [noteText, setNoteText] = useState("");

  const claim = useMutation({ mutationFn: () => api.deskClaim(number), onSuccess: onDone });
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

  const isNew = ticket.status === "new";
  const locked = ticket.status === "pending_approval";
  const finished = ["closed", "rejected", "cancelled"].includes(ticket.status);

  return (
    <Card>
      <CardHeader><CardTitle>Thao tác</CardTitle></CardHeader>
      <CardContent className="space-y-5 text-sm">
        <div className="flex items-center gap-3">
          <Button disabled={claim.isPending || finished} onClick={() => claim.mutate()}>Nhận việc</Button>
          <InlineError error={claim.error} />
        </div>

        {isNew && (
          <section aria-label="Phân loại" className="space-y-2">
            <h3 className="font-medium">Phân loại và xác nhận ưu tiên</h3>
            <p className="text-muted-foreground">
              Ưu tiên đề xuất: {ticket.priority}. Giữ nguyên hoặc chọn mức khác rồi xác nhận.
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <Select className="w-24" aria-label="Ưu tiên" value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
                {PRIORITIES.map((value) => <option key={value}>{value}</option>)}
              </Select>
              <Input className="min-w-64 flex-1" aria-label="Ghi chú phân loại" placeholder="Ghi chú (tùy chọn)" value={triageNote} onChange={(e) => setTriageNote(e.target.value)} />
              <Button disabled={triage.isPending} onClick={() => triage.mutate()}>Xác nhận ưu tiên {priority}</Button>
            </div>
            <InlineError error={triage.error} />
          </section>
        )}

        {!isNew && (
          <section aria-label="Đổi trạng thái" className="space-y-2">
            <h3 className="font-medium">Đổi trạng thái</h3>
            {locked ? (
              <p className="text-muted-foreground">Ticket đang chờ phê duyệt; chỉ kết quả phê duyệt mới chuyển được.</p>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <Select className="w-52" aria-label="Trạng thái mới" value={status} onChange={(e) => setStatus(e.target.value as TicketStatus)}>
                  {STATUS_CHOICES.map((value) => <option key={value} value={value}>{statusLabel(value)}</option>)}
                </Select>
                <Input className="min-w-64 flex-1" aria-label="Ghi chú đổi trạng thái" placeholder="Ghi chú (tùy chọn)" value={statusNote} onChange={(e) => setStatusNote(e.target.value)} />
                <Button disabled={changeStatus.isPending || finished} onClick={() => changeStatus.mutate()}>Cập nhật</Button>
              </div>
            )}
            <InlineError error={changeStatus.error} />
          </section>
        )}

        <section aria-label="Ghi chú nội bộ" className="space-y-2">
          <h3 className="font-medium">Ghi chú nội bộ (người yêu cầu không thấy)</h3>
          <Textarea rows={3} aria-label="Nội dung ghi chú" value={noteText} maxLength={2000} onChange={(e) => setNoteText(e.target.value)} />
          <Button variant="outline" disabled={addNote.isPending || noteText.trim() === ""} onClick={() => addNote.mutate()}>Thêm ghi chú</Button>
          <InlineError error={addNote.error} />
        </section>
      </CardContent>
    </Card>
  );
}
