import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import type { DeskFilter } from "@/api/endpoints";
import type { AssignedGroup, DeskTicket, DeskTicketPage, DeskTicketSummary, Priority, TicketStatus } from "@/api/types";
import { Pager } from "@/components/Pager";
import { AiSummary, DetailHeader, EventList, FieldHeading, PageShell } from "@/components/Shared";
import { DetailSkeleton, EmptyState, ErrorState, InlineError, NoMatchState, TableSkeleton } from "@/components/States";
import { PriorityBadge, SlaBreachedBadge, StatusBadge } from "@/components/TicketBadges";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";
import { RowLink, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import {
  categoryText,
  channelLabel,
  formatDateTime,
  GROUP_LABEL,
  groupLabel,
  impactLabel,
  PRIORITIES,
  PRIORITY_LABEL,
  STATUSES,
  statusLabel,
  urgencyLabel,
  verificationLabel,
} from "@/lib/format";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { cleanSearchText, MAX_SEARCH_CHARS } from "@/lib/search";
import { useClearFilters, useFilterUpdate, usePage, useSearchParam } from "@/lib/useSearchParam";

const PAGE_SIZE = 25;
const BACK_TO_QUEUE = { to: "/desk", label: "Về hàng đợi" };
const FILTER_PARAMS = ["status", "priority", "group", "q", "mine"] as const;
const GROUPS = Object.keys(GROUP_LABEL) as AssignedGroup[];
// The server refuses these two moves anyway (HO-007): new goes through triage, and only an
// approval takes a ticket out of pending_approval. Offering them would only produce errors.
const STATUS_CHOICES = STATUSES.filter((s) => s !== "new" && s !== "triaged" && s !== "pending_approval");

const MINE_ON = "1";

interface FilterBarProps {
  status: string;
  priority: string;
  group: string;
  q: string;
  mine: boolean;
  filtered: boolean;
  onChange: (name: (typeof FILTER_PARAMS)[number], value: string) => void;
  onClear: () => void;
}

function FilterBar({ status, priority, group, q, mine, filtered, onChange, onClear }: FilterBarProps) {
  const [draft, setDraft] = useState(q);
  const [syncedQ, setSyncedQ] = useState(q);
  if (q !== syncedQ) {
    // The address changed from outside (clear filters, back, forward): the field follows it.
    setSyncedQ(q);
    setDraft(q);
  }
  const search = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    onChange("q", draft);
  };
  return (
    <div className="mb-3 flex shrink-0 flex-wrap items-center gap-4">
      <form role="search" aria-label="Tìm ticket" className="flex items-center gap-2" onSubmit={search}>
        <Input
          name="q"
          type="search"
          aria-label="Tìm theo mã hoặc tiêu đề"
          placeholder="Tìm theo mã hoặc tiêu đề"
          className="w-64"
          maxLength={MAX_SEARCH_CHARS}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
        <Button type="submit" variant="outline">
          Tìm
        </Button>
      </form>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          className="size-4 accent-primary"
          checked={mine}
          onChange={(e) => onChange("mine", e.target.checked ? MINE_ON : "")}
        />
        Của tôi
      </label>
      <label className="flex items-center gap-2">
        Trạng thái
        <Select className="w-44" value={status} onChange={(e) => onChange("status", e.target.value)}>
          <option value="">Tất cả</option>
          {STATUSES.map((value) => (
            <option key={value} value={value}>{statusLabel(value)}</option>
          ))}
        </Select>
      </label>
      <label className="flex items-center gap-2">
        Ưu tiên
        <Select className="w-28" value={priority} onChange={(e) => onChange("priority", e.target.value)}>
          <option value="">Tất cả</option>
          {PRIORITIES.map((value) => (
            <option key={value}>{value}</option>
          ))}
        </Select>
      </label>
      <label className="flex items-center gap-2">
        Nhóm
        <Select className="w-36" value={group} onChange={(e) => onChange("group", e.target.value)}>
          <option value="">Tất cả</option>
          {GROUPS.map((value) => (
            <option key={value} value={value}>{GROUP_LABEL[value]}</option>
          ))}
        </Select>
      </label>
      {filtered && (
        <Button variant="ghost" size="sm" onClick={onClear}>
          Xóa bộ lọc
        </Button>
      )}
    </div>
  );
}

export function DeskQueuePage() {
  const [status] = useSearchParam("status");
  const [priority] = useSearchParam("priority");
  const [group] = useSearchParam("group");
  const [qParam] = useSearchParam("q");
  const [mineParam] = useSearchParam("mine");
  const q = cleanSearchText(qParam);
  const mine = mineParam === MINE_ON;
  const { page, offset, goToPage } = usePage(PAGE_SIZE);
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);

  const filter: DeskFilter = {
    q: q || undefined,
    mine: mine || undefined,
    status: status ? [status as TicketStatus] : undefined,
    priority: (priority || undefined) as Priority | undefined,
    group: (group || undefined) as AssignedGroup | undefined,
    limit: PAGE_SIZE,
    offset,
  };
  const queue = useQuery({ queryKey: ["desk", "queue", filter], queryFn: () => api.deskQueue(filter),
    placeholderData: keepRowsOfSameList<DeskTicketPage>(filter),
    refetchInterval: 20_000,
  });
  const filtered = Boolean(status || priority || group || q || mine);
  const total = queue.data?.total ?? 0;
  const items = queue.data?.items ?? [];
  const hasNothingYet = queue.isSuccess && total === 0 && !filtered;

  return (
    <PageShell title="Hàng đợi IT" wide fill>
      {!hasNothingYet && (
        <FilterBar
          status={status}
          priority={priority}
          group={group}
          q={q}
          mine={mine}
          filtered={filtered}
          onChange={(name, value) => changeFilter({ [name]: value })}
          onClear={clearFilters}
        />
      )}
      {queue.isPending && <TableSkeleton columns={6} />}
      {queue.isError && <ErrorState error={queue.error} onRetry={() => void queue.refetch()} backTo={BACK_TO_QUEUE} />}
      {queue.isSuccess && total === 0 && (
        filtered ? (
          <NoMatchState subject="ticket" onClear={clearFilters} />
        ) : (
          <EmptyState title="Hàng đợi trống." hint="Chưa có ticket nào cần xử lý." />
        )
      )}
      {items.length > 0 && <QueueTable items={items} busy={queue.isPlaceholderData} />}
      {queue.isSuccess && <Pager page={page} pageSize={PAGE_SIZE} total={total} onPageChange={goToPage} loading={queue.isPlaceholderData} />}
    </PageShell>
  );
}

function QueueTable({ items, busy }: { items: readonly DeskTicketSummary[]; busy: boolean }) {
  return (
    <Table label="Danh sách ticket trong hàng đợi" busy={busy}>
      <thead>
        <tr>
          <TableHead>Mã</TableHead>
          <TableHead>Tiêu đề</TableHead>
          <TableHead>Trạng thái</TableHead>
          <TableHead>Ưu tiên</TableHead>
          <TableHead>Nhóm</TableHead>
          <TableHead>Người xử lý</TableHead>
          <TableHead numeric>Hạn xử lý</TableHead>
          <TableHead numeric>Cập nhật</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((ticket) => (
          <TableRow key={ticket.number}>
            <TableCell className="whitespace-nowrap tabular-nums">
              <RowLink to={`/desk/${ticket.number}`} fullText={ticket.subject}>{ticket.number}</RowLink>
            </TableCell>
            <TableCell className="w-full min-w-48 max-w-0">
              <TruncatedText text={ticket.subject} />
            </TableCell>
            <TableCell><StatusBadge status={ticket.status} /></TableCell>
            <TableCell><PriorityBadge priority={ticket.priority} /></TableCell>
            <TableCell className="whitespace-nowrap">{groupLabel(ticket.assigned_group)}</TableCell>
            <TableCell className="whitespace-nowrap">{ticket.assignee_name ?? "Chưa nhận"}</TableCell>
            <TableCell numeric className="whitespace-nowrap">
              {ticket.sla_breached ? <SlaBreachedBadge /> : formatDateTime(ticket.sla_resolve_due)}
            </TableCell>
            <TableCell numeric className="whitespace-nowrap">{formatDateTime(ticket.updated_at)}</TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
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
    <PageShell>
      {detail.isPending && <DetailSkeleton />}
      {detail.isError && <ErrorState error={detail.error} onRetry={() => void detail.refetch()} backTo={BACK_TO_QUEUE} />}
      {ticket && (
        <>
          <DetailHeader
            number={ticket.number}
            subject={ticket.subject}
            badges={
              <>
                <StatusBadge status={ticket.status} />
                <PriorityBadge priority={ticket.priority} />
                {!ticket.priority_confirmed && <Badge tone="warning">Ưu tiên chưa xác nhận</Badge>}
                {ticket.sla_breached && <SlaBreachedBadge />}
              </>
            }
          />
          <div className="flex flex-col gap-4">
            <Card>
              <CardContent className="flex flex-col gap-4">
                <div>
                  <FieldHeading>Mô tả</FieldHeading>
                  <p className="whitespace-pre-wrap">{ticket.description}</p>
                </div>
                <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
                  <dt className="text-muted-foreground">Người yêu cầu</dt>
                  <dd>{ticket.requester_name ?? "Chưa xác định"} {ticket.requester_code && `(${ticket.requester_code})`}</dd>
                  <dt className="text-muted-foreground">Mức xác minh</dt>
                  <dd>{verificationLabel(ticket.requester_verification)}</dd>
                  <dt className="text-muted-foreground">Phân loại</dt>
                  <dd>
                    {categoryText(ticket.category, ticket.subcategory)} · tác động: {impactLabel(ticket.impact).toLowerCase()} · mức khẩn: {urgencyLabel(ticket.urgency).toLowerCase()}
                  </dd>
                  <dt className="text-muted-foreground">Nhóm, người nhận</dt>
                  <dd>{groupLabel(ticket.assigned_group)} · {ticket.assignee_name ?? "chưa nhận"}</dd>
                  <dt className="text-muted-foreground">Hạn phản hồi</dt>
                  <dd className="tabular-nums">{formatDateTime(ticket.sla_response_due)}</dd>
                  <dt className="text-muted-foreground">Hạn xử lý</dt>
                  <dd className="tabular-nums">{formatDateTime(ticket.sla_resolve_due)}</dd>
                  <dt className="text-muted-foreground">Kênh</dt>
                  <dd>{channelLabel(ticket.channel)}</dd>
                </dl>
                <AiSummary text={ticket.agent_summary} label={ticket.agent_summary_label} unlessSameAs={ticket.description} />
              </CardContent>
            </Card>
            <DeskActions ticket={ticket} onDone={refresh} />
            <Card>
              <CardHeader><CardTitle>Lịch sử và ghi chú nội bộ</CardTitle></CardHeader>
              <CardContent><EventList events={ticket.events} /></CardContent>
            </Card>
          </div>
        </>
      )}
    </PageShell>
  );
}

function Field({ label, htmlFor, children }: { label: string; htmlFor: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={htmlFor} className="font-medium">{label}</label>
      {children}
    </div>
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
      <CardContent className="flex flex-col gap-6">
        <section aria-labelledby="claim-heading" className="flex flex-col gap-2">
          <h3 id="claim-heading" className="font-semibold">Người xử lý</h3>
          <p className="text-muted-foreground">Hiện tại: {ticket.assignee_name ?? "chưa có người nhận"}.</p>
          <div className="flex items-center gap-3">
            <Button variant="secondary" loading={claim.isPending} disabled={finished} onClick={() => claim.mutate()}>Nhận ticket này</Button>
            <InlineError error={claim.error} />
          </div>
        </section>

        {isNew && (
          <section aria-labelledby="triage-heading" className="flex flex-col gap-3">
            <h3 id="triage-heading" className="font-semibold">Phân loại và xác nhận ưu tiên</h3>
            <p className="text-muted-foreground">
              Ưu tiên đề xuất: {ticket.priority}. Giữ nguyên hoặc chọn mức khác rồi xác nhận.
            </p>
            <Field label="Ưu tiên" htmlFor="triage-priority">
              <Select id="triage-priority" className="w-48" value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
                {PRIORITIES.map((value) => <option key={value} value={value}>{value} - {PRIORITY_LABEL[value]}</option>)}
              </Select>
            </Field>
            <Field label="Ghi chú phân loại (tùy chọn)" htmlFor="triage-note">
              <Input id="triage-note" value={triageNote} onChange={(e) => setTriageNote(e.target.value)} />
            </Field>
            <div><Button loading={triage.isPending} onClick={() => triage.mutate()}>Xác nhận ưu tiên {priority}</Button></div>
            <InlineError error={triage.error} />
          </section>
        )}

        {!isNew && (
          <section aria-labelledby="status-heading" className="flex flex-col gap-3">
            <h3 id="status-heading" className="font-semibold">Đổi trạng thái</h3>
            {locked ? (
              <p className="text-muted-foreground">Ticket đang chờ phê duyệt; chỉ kết quả phê duyệt mới chuyển được.</p>
            ) : (
              <>
                <Field label="Trạng thái mới" htmlFor="status-next">
                  <Select id="status-next" className="w-60" value={status} onChange={(e) => setStatus(e.target.value as TicketStatus)}>
                    {STATUS_CHOICES.map((value) => <option key={value} value={value}>{statusLabel(value)}</option>)}
                  </Select>
                </Field>
                <Field label="Ghi chú đổi trạng thái (tùy chọn)" htmlFor="status-note">
                  <Input id="status-note" value={statusNote} onChange={(e) => setStatusNote(e.target.value)} />
                </Field>
                <div><Button loading={changeStatus.isPending} disabled={finished} onClick={() => changeStatus.mutate()}>Cập nhật trạng thái</Button></div>
              </>
            )}
            <InlineError error={changeStatus.error} />
          </section>
        )}

        <section aria-labelledby="note-heading" className="flex flex-col gap-3">
          <h3 id="note-heading" className="font-semibold">Ghi chú nội bộ</h3>
          <p className="text-muted-foreground">Người yêu cầu không nhìn thấy ghi chú này.</p>
          <Field label="Nội dung ghi chú" htmlFor="internal-note">
            <Textarea id="internal-note" rows={3} value={noteText} maxLength={2000} onChange={(e) => setNoteText(e.target.value)} />
          </Field>
          <div><Button variant="outline" loading={addNote.isPending} disabled={noteText.trim() === ""} onClick={() => addNote.mutate()}>Thêm ghi chú nội bộ</Button></div>
          <InlineError error={addNote.error} />
        </section>
      </CardContent>
    </Card>
  );
}
