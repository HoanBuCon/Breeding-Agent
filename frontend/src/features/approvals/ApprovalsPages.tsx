import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type KeyboardEvent } from "react";
import { useParams } from "react-router-dom";
import { api, type ApprovalsFilter } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import type { ApprovalList } from "@/api/types";
import { Pager } from "@/components/Pager";
import { AiSummary, DetailHeader, FieldHeading, PageShell } from "@/components/Shared";
import { DetailSkeleton, EmptyState, ErrorState, InlineError, TableSkeleton } from "@/components/States";
import { ApprovalStatusBadge } from "@/components/TicketBadges";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { RowLink, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import {
  approvalActionLabel,
  approvalDetailLabel,
  approvalStatusLabel,
  decisionNoteText,
  errorFieldText,
  formatDateTime,
  PROCESSED_APPROVAL_STATUSES,
  statusLabel,
  verificationLabel,
} from "@/lib/format";
import { ME_KEY } from "@/features/auth/session";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { useFilterUpdate, usePage, useSearchParam } from "@/lib/useSearchParam";

const BACK_TO_LIST = { to: "/approvals", label: "Về danh sách phê duyệt" };
const REJECT_NEEDS_REASON = "Hãy nhập lý do từ chối.";
const REJECTION_REASON_ERROR = "invalid_rejection_reason";
const PAGE_SIZE = 25;

const TABS = [
  { id: "pending", label: "Chờ duyệt", status: ["pending"], empty: "Không có yêu cầu nào đang chờ bạn phê duyệt.", hint: "Yêu cầu mới sẽ xuất hiện ở đây và trên thanh điều hướng." },
  { id: "done", label: "Đã xử lý", status: PROCESSED_APPROVAL_STATUSES, empty: "Bạn chưa xử lý yêu cầu nào.", hint: "Yêu cầu đã duyệt, từ chối hoặc hết hạn sẽ xuất hiện ở đây." },
] as const;

type TabId = (typeof TABS)[number]["id"];

const tabFrom = (param: string) => TABS.find((tab) => tab.id === param) ?? TABS[0];

function ApprovalTabs({ active, onChange }: { active: TabId; onChange: (tab: TabId) => void }) {
  const move = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const target = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: TABS.length - 1 }[event.key];
    if (target === undefined) return;
    event.preventDefault();
    const next = TABS[(target + TABS.length) % TABS.length]!;
    onChange(next.id);
    document.getElementById(`approvals-tab-${next.id}`)?.focus();
  };
  return (
    <div role="tablist" aria-label="Trạng thái yêu cầu" className="mb-3 flex shrink-0 gap-1 border-b border-border">
      {TABS.map((tab, index) => {
        const selected = tab.id === active;
        return (
          <button
            key={tab.id}
            id={`approvals-tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls="approvals-panel"
            tabIndex={selected ? 0 : -1}
            className={
              selected
                ? "-mb-px border-b-2 border-primary px-3 py-2 font-medium text-foreground pointer-coarse:min-h-11"
                : "-mb-px border-b-2 border-transparent px-3 py-2 text-muted-foreground hover:text-foreground pointer-coarse:min-h-11"
            }
            onClick={() => onChange(tab.id)}
            onKeyDown={(event) => move(event, index)}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}

export function ApprovalsPage() {
  const [tabParam] = useSearchParam("tab");
  const tab = tabFrom(tabParam);
  const { page, offset, goToPage } = usePage(PAGE_SIZE);
  const changeFilter = useFilterUpdate();
  const filter: ApprovalsFilter = { status: tab.status, limit: PAGE_SIZE, offset };
  const approvals = useQuery({ queryKey: ["approvals", "list", filter], queryFn: () => api.approvals(filter),
    placeholderData: keepRowsOfSameList<ApprovalList>(filter),
    refetchInterval: 30_000,
  });
  const total = approvals.data?.total ?? 0;
  const items = approvals.data?.items ?? [];
  return (
    <PageShell title="Yêu cầu phê duyệt" wide fill>
      <ApprovalTabs active={tab.id} onChange={(id) => changeFilter({ tab: id === TABS[0].id ? "" : id })} />
      <div role="tabpanel" id="approvals-panel" className="flex min-h-0 flex-1 flex-col" aria-labelledby={`approvals-tab-${tab.id}`}>
        {approvals.isPending && <TableSkeleton columns={7} />}
        {approvals.isError && <ErrorState error={approvals.error} onRetry={() => void approvals.refetch()} backTo={BACK_TO_LIST} />}
        {approvals.isSuccess && total === 0 && <EmptyState title={tab.empty} hint={tab.hint} />}
        {items.length > 0 && (
          <Table label={`Danh sách yêu cầu: ${tab.label.toLowerCase()}`} busy={approvals.isPlaceholderData}>
            <thead>
              <tr>
                <TableHead>Mã</TableHead>
                <TableHead>Loại yêu cầu</TableHead>
                <TableHead>Tiêu đề ticket</TableHead>
                <TableHead>Người yêu cầu</TableHead>
                <TableHead>Xác minh</TableHead>
                <TableHead>Trạng thái</TableHead>
                <TableHead numeric>Gửi lúc</TableHead>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <TableRow key={item.approval_number}>
                  <TableCell className="whitespace-nowrap tabular-nums">
                    <RowLink to={`/approvals/${item.approval_number}`} fullText={item.justification}>
                      {item.approval_number}
                    </RowLink>
                  </TableCell>
                  <TableCell className="whitespace-nowrap">{approvalActionLabel(item.action_type)}</TableCell>
                  <TableCell className="w-full min-w-48 max-w-0">
                    <TruncatedText text={item.ticket_subject} />
                  </TableCell>
                  <TableCell className="whitespace-nowrap">
                    {item.requester_name} <span className="text-muted-foreground tabular-nums">({item.requester_code})</span>
                  </TableCell>
                  <TableCell><Badge>{verificationLabel(item.requester_verification)}</Badge></TableCell>
                  <TableCell><ApprovalStatusBadge status={item.status} /></TableCell>
                  <TableCell numeric className="whitespace-nowrap">{formatDateTime(item.created_at)}</TableCell>
                </TableRow>
              ))}
            </tbody>
          </Table>
        )}
        {approvals.isSuccess && <Pager page={page} pageSize={PAGE_SIZE} total={total} onPageChange={goToPage} loading={approvals.isPlaceholderData} />}
      </div>
    </PageShell>
  );
}

export function ApprovalPage() {
  const { number = "" } = useParams();
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const [noteError, setNoteError] = useState<string | null>(null);
  const detail = useQuery({ queryKey: ["approvals", number], queryFn: () => api.approval(number) });

  const decide = useMutation({
    mutationFn: (approve: boolean) => api.decide(number, approve, note.trim() || undefined),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
      void queryClient.invalidateQueries({ queryKey: ME_KEY });
    },
  });

  const reject = () => {
    if (note.trim() === "") {
      setNoteError(REJECT_NEEDS_REASON);
      document.getElementById("decision-note")?.focus();
      return;
    }
    decide.mutate(false);
  };

  const refusal = decide.error instanceof ApiError && decide.error.code === REJECTION_REASON_ERROR ? decide.error : null;
  const reasonError = noteError ?? refusal?.message ?? null;
  const approval = detail.data;
  const pending = approval?.status === "pending";
  const details = Object.entries(approval?.details ?? {});

  return (
    <PageShell>
      {detail.isPending && <DetailSkeleton />}
      {detail.isError && <ErrorState error={detail.error} onRetry={() => void detail.refetch()} backTo={BACK_TO_LIST} />}
      {approval && (
        <>
          <DetailHeader
            number={approval.approval_number}
            subject={approval.ticket_subject}
            badges={<ApprovalStatusBadge status={approval.status} />}
          />
          <div className="flex flex-col gap-4">
            <Card>
              <CardContent className="flex flex-col gap-4">
                <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
                  <dt className="text-muted-foreground">Người yêu cầu</dt>
                  <dd>{approval.requester_name} ({approval.requester_code})</dd>
                  <dt className="text-muted-foreground">Mức xác minh</dt>
                  <dd>{verificationLabel(approval.requester_verification)}</dd>
                  <dt className="text-muted-foreground">Ticket</dt>
                  <dd className="tabular-nums">{approval.ticket_number}</dd>
                  <dt className="text-muted-foreground">Gửi lúc</dt>
                  <dd className="tabular-nums">{formatDateTime(approval.created_at)}</dd>
                  <dt className="text-muted-foreground">Hết hạn</dt>
                  <dd className="tabular-nums">{formatDateTime(approval.expires_at)}</dd>
                  {details.map(([key, value]) => (
                    <div key={key} className="contents">
                      <dt className="text-muted-foreground">{approvalDetailLabel(key)}</dt>
                      <dd>{errorFieldText(value)}</dd>
                    </div>
                  ))}
                </dl>
                <div>
                  <FieldHeading>Lý do của người xin (nguyên văn)</FieldHeading>
                  <blockquote className="whitespace-pre-wrap rounded-md border border-border bg-muted p-3">
                    {approval.justification}
                  </blockquote>
                </div>
                <div>
                  <FieldHeading>Mô tả ticket</FieldHeading>
                  <p className="whitespace-pre-wrap">{approval.ticket_description}</p>
                </div>
                <AiSummary text={approval.ticket_summary} label={approval.ticket_summary_label} unlessSameAs={approval.ticket_description} />
                {approval.decision_note && (
                  <p>
                    <span className="text-muted-foreground">Ghi chú quyết định:</span> {decisionNoteText(approval.decision_note)}
                  </p>
                )}
              </CardContent>
            </Card>

            {pending && !decide.isSuccess && (
              <Card>
                <CardHeader>
                  <CardTitle>Quyết định</CardTitle>
                </CardHeader>
                <CardContent className="flex flex-col gap-3">
                  <div className="flex flex-col gap-1">
                    <label htmlFor="decision-note" className="font-medium">Ghi chú quyết định (bắt buộc khi từ chối)</label>
                    <Textarea
                      id="decision-note"
                      rows={3}
                      value={note}
                      maxLength={1000}
                      aria-invalid={reasonError !== null}
                      aria-describedby={reasonError ? "decision-note-error" : undefined}
                      onChange={(e) => {
                        setNote(e.target.value);
                        setNoteError(null);
                        if (refusal) decide.reset();
                      }}
                    />
                    {reasonError && (
                      <p id="decision-note-error" role="alert" className="text-destructive">
                        {reasonError}
                      </p>
                    )}
                  </div>
                  <InlineError error={refusal ? null : decide.error} />
                  <div className="flex items-center justify-between gap-3">
                    <Button variant="destructive" disabled={decide.isPending} onClick={reject}>
                      Từ chối yêu cầu
                    </Button>
                    <Button loading={decide.isPending} onClick={() => decide.mutate(true)}>
                      Phê duyệt yêu cầu
                    </Button>
                  </div>
                </CardContent>
              </Card>
            )}
            {decide.isSuccess && (
              <p role="status" className="rounded-md border border-border bg-card p-3">
                Đã ghi quyết định: {approvalStatusLabel(decide.data.approval_status)}. Ticket {decide.data.ticket_number} ở trạng thái{" "}
                {statusLabel(decide.data.ticket_status).toLowerCase()}.
              </p>
            )}
          </div>
        </>
      )}
    </PageShell>
  );
}
