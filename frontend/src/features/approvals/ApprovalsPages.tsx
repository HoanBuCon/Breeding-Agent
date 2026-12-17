import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { AiSummary, PageShell } from "@/components/Shared";
import { Empty, ErrorBox, InlineError, Loading } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { errorFieldText, formatDateTime } from "@/lib/format";
import { ME_KEY } from "@/features/auth/session";

const APPROVAL_STATUS_LABEL: Record<string, string> = {
  pending: "Chờ duyệt",
  approved: "Đã duyệt",
  executed: "Đã duyệt và thực hiện",
  rejected: "Đã từ chối",
  expired: "Hết hạn",
  execution_failed: "Đã duyệt, thực hiện lỗi",
  cancelled: "Đã hủy",
};

export function ApprovalsPage() {
  const approvals = useQuery({ queryKey: ["approvals"], queryFn: api.approvals, refetchInterval: 30_000 });
  return (
    <PageShell title="Yêu cầu chờ tôi phê duyệt">
      {approvals.isPending && <Loading />}
      {approvals.isError && <ErrorBox error={approvals.error} onRetry={() => void approvals.refetch()} />}
      {approvals.data?.items.length === 0 && <Empty>Không có yêu cầu nào đang chờ.</Empty>}
      {approvals.data && approvals.data.items.length > 0 && (
        <Card>
          <ul>
            {approvals.data.items.map((item) => (
              <li key={item.approval_number} className="border-b border-border last:border-b-0">
                <Link to={`/approvals/${item.approval_number}`} className="block p-3 hover:bg-muted">
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <span className="font-mono">{item.approval_number}</span>
                    <span className="font-medium">{item.requester_name}</span>
                    <span className="text-muted-foreground">({item.requester_code})</span>
                    <Badge tone="warning">{item.requester_verification}</Badge>
                    <span className="ml-auto text-xs text-muted-foreground">{formatDateTime(item.created_at)}</span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">{item.justification}</p>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </PageShell>
  );
}

export function ApprovalPage() {
  const { number = "" } = useParams();
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const detail = useQuery({ queryKey: ["approvals", number], queryFn: () => api.approval(number) });

  const decide = useMutation({
    mutationFn: (approve: boolean) => api.decide(number, approve, note.trim() || undefined),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
      void queryClient.invalidateQueries({ queryKey: ME_KEY });
    },
  });

  const approval = detail.data;
  const pending = approval?.status === "pending";
  const details = Object.entries(approval?.details ?? {});

  return (
    <PageShell title={`Phê duyệt ${number}`} back={{ to: "/approvals", label: "Danh sách chờ duyệt" }}>
      {detail.isPending && <Loading />}
      {detail.isError && <ErrorBox error={detail.error} onRetry={() => void detail.refetch()} />}
      {approval && (
        <div className="space-y-4">
          <Card>
            <CardHeader className="flex flex-wrap items-center gap-2">
              <CardTitle className="flex-1">{approval.ticket_subject}</CardTitle>
              <Badge tone={pending ? "warning" : "neutral"}>
                {APPROVAL_STATUS_LABEL[approval.status] ?? approval.status}
              </Badge>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <dl className="grid grid-cols-[10rem_1fr] gap-2">
                <dt className="text-muted-foreground">Người yêu cầu</dt>
                <dd>{approval.requester_name} ({approval.requester_code})</dd>
                <dt className="text-muted-foreground">Mức xác minh</dt>
                <dd>{approval.requester_verification}</dd>
                <dt className="text-muted-foreground">Ticket</dt>
                <dd className="font-mono">{approval.ticket_number}</dd>
                <dt className="text-muted-foreground">Gửi lúc</dt>
                <dd>{formatDateTime(approval.created_at)}</dd>
                <dt className="text-muted-foreground">Hết hạn</dt>
                <dd>{formatDateTime(approval.expires_at)}</dd>
                {details.map(([key, value]) => (
                  <div key={key} className="contents">
                    <dt className="text-muted-foreground">{key}</dt>
                    <dd>{errorFieldText(value)}</dd>
                  </div>
                ))}
              </dl>
              <div>
                <p className="mb-1 text-xs font-semibold text-muted-foreground">Lý do của người xin (nguyên văn)</p>
                <blockquote className="whitespace-pre-wrap rounded-md border border-border bg-muted p-3">
                  {approval.justification}
                </blockquote>
              </div>
              <div>
                <p className="mb-1 text-xs font-semibold text-muted-foreground">Mô tả ticket</p>
                <p className="whitespace-pre-wrap">{approval.ticket_description}</p>
              </div>
              <AiSummary text={approval.ticket_summary} label={approval.ticket_summary_label} />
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
              <CardContent className="space-y-3">
                <label className="block text-sm">
                  Ghi chú (tùy chọn)
                  <Textarea className="mt-1" rows={3} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
                </label>
                <InlineError error={decide.error} />
                <div className="flex gap-2">
                  <Button disabled={decide.isPending} onClick={() => decide.mutate(true)}>
                    Duyệt
                  </Button>
                  <Button variant="destructive" disabled={decide.isPending} onClick={() => decide.mutate(false)}>
                    Từ chối
                  </Button>
                </div>
              </CardContent>
            </Card>
          )}
          {decide.isSuccess && (
            <p role="status" className="rounded-md border border-border bg-card p-3 text-sm">
              Đã ghi quyết định: {APPROVAL_STATUS_LABEL[decide.data.approval_status] ?? decide.data.approval_status}. Ticket{" "}
              {decide.data.ticket_number} ở trạng thái {decide.data.ticket_status}.
            </p>
          )}
        </div>
      )}
    </PageShell>
  );
}
