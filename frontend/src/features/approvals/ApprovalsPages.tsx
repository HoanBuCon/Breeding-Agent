import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { AiSummary, DetailHeader, FieldHeading, PageShell } from "@/components/Shared";
import { DetailSkeleton, EmptyState, ErrorState, InlineError, TableSkeleton } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { RowLink, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import {
  approvalDetailLabel,
  approvalStatusLabel,
  errorFieldText,
  formatDateTime,
  statusLabel,
  verificationLabel,
} from "@/lib/format";
import { ME_KEY } from "@/features/auth/session";

const BACK_TO_LIST = { to: "/approvals", label: "Về danh sách chờ duyệt" };
const REJECT_NEEDS_REASON = "Hãy nhập lý do từ chối để người yêu cầu biết cần làm gì tiếp.";

export function ApprovalsPage() {
  const approvals = useQuery({ queryKey: ["approvals"], queryFn: api.approvals, refetchInterval: 30_000 });
  return (
    <PageShell title="Yêu cầu chờ tôi phê duyệt">
      {approvals.isPending && <TableSkeleton columns={5} />}
      {approvals.isError && <ErrorState error={approvals.error} onRetry={() => void approvals.refetch()} backTo={BACK_TO_LIST} />}
      {approvals.data?.items.length === 0 && (
        <EmptyState title="Không có yêu cầu nào đang chờ bạn phê duyệt." hint="Yêu cầu mới sẽ xuất hiện ở đây và trên thanh điều hướng." />
      )}
      {approvals.data && approvals.data.items.length > 0 && (
        <Table label="Danh sách yêu cầu chờ phê duyệt">
          <thead>
            <tr>
              <TableHead>Mã</TableHead>
              <TableHead>Người yêu cầu</TableHead>
              <TableHead>Xác minh</TableHead>
              <TableHead>Lý do</TableHead>
              <TableHead numeric>Gửi lúc</TableHead>
            </tr>
          </thead>
          <tbody>
            {approvals.data.items.map((item) => (
              <TableRow key={item.approval_number}>
                <TableCell className="whitespace-nowrap tabular-nums">
                  <RowLink to={`/approvals/${item.approval_number}`} fullText={item.justification}>
                    {item.approval_number}
                  </RowLink>
                </TableCell>
                <TableCell className="whitespace-nowrap">
                  {item.requester_name} <span className="text-muted-foreground tabular-nums">({item.requester_code})</span>
                </TableCell>
                <TableCell><Badge>{verificationLabel(item.requester_verification)}</Badge></TableCell>
                <TableCell className="w-full min-w-48 max-w-0">
                  <TruncatedText text={item.justification} />
                </TableCell>
                <TableCell numeric className="whitespace-nowrap">{formatDateTime(item.created_at)}</TableCell>
              </TableRow>
            ))}
          </tbody>
        </Table>
      )}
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
            badges={<Badge tone={pending ? "warning" : "neutral"}>{approvalStatusLabel(approval.status)}</Badge>}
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
                    <span className="text-muted-foreground">Ghi chú quyết định:</span> {approval.decision_note}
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
                      aria-invalid={noteError !== null}
                      aria-describedby={noteError ? "decision-note-error" : undefined}
                      onChange={(e) => {
                        setNote(e.target.value);
                        setNoteError(null);
                      }}
                    />
                    {noteError && (
                      <p id="decision-note-error" role="alert" className="text-destructive">
                        {noteError}
                      </p>
                    )}
                  </div>
                  <InlineError error={decide.error} />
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
