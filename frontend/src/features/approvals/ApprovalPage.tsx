import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { AiSummary, DetailHeader, FieldHeading, PageShell } from "@/components/Shared";
import { DetailSkeleton, ErrorState, InlineError } from "@/components/States";
import { ApprovalStatusBadge } from "@/components/TicketBadges";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import {
  approvalDetailLabel,
  approvalStatusLabel,
  decisionNoteText,
  errorFieldText,
  formatDateTime,
  statusLabel,
  verificationLabel,
} from "@/lib/format";
import { ME_KEY } from "@/features/auth/session";

const BACK_TO_LIST = { to: "/approvals", label: "Về danh sách phê duyệt" };
const REJECT_NEEDS_REASON = "Hãy nhập lý do từ chối.";
const REJECTION_REASON_ERROR = "invalid_rejection_reason";
const MAX_NOTE_CHARS = 500;
const NOTE_HELP = "Người yêu cầu sẽ đọc được lý do từ chối. Ghi chú khi phê duyệt không được gửi cho người yêu cầu.";

export function ApprovalPage() {
  const { number = "" } = useParams();
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const [noteError, setNoteError] = useState<string | null>(null);
  const [confirmingReject, setConfirmingReject] = useState(false);
  const toast = useToast();
  const detail = useQuery({ queryKey: ["approvals", number], queryFn: () => api.approval(number) });

  const decide = useMutation({
    mutationFn: (approve: boolean) => api.decide(number, approve, note.trim() || undefined),
    onSuccess: () => toast.show({ message: "Đã ghi quyết định phê duyệt." }),
    onSettled: () => {
      setConfirmingReject(false);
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
    setConfirmingReject(true);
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
                  <blockquote className="whitespace-pre-wrap break-words rounded-md border border-border bg-muted p-3">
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
                    <p id="decision-note-help" className="text-muted-foreground">{NOTE_HELP}</p>
                    <Textarea
                      id="decision-note"
                      rows={3}
                      value={note}
                      maxLength={MAX_NOTE_CHARS}
                      aria-invalid={reasonError !== null}
                      aria-describedby={reasonError ? "decision-note-help decision-note-error" : "decision-note-help"}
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
            <ConfirmDialog
              open={confirmingReject}
              onOpenChange={setConfirmingReject}
              title={`Từ chối yêu cầu ${approval.approval_number}?`}
              description="Yêu cầu sẽ chuyển sang trạng thái bị từ chối và không thể hoàn tác. Người yêu cầu sẽ đọc được lý do dưới đây ở kết quả trong chat và trên trang ticket của họ."
              confirmLabel="Từ chối yêu cầu"
              tone="destructive"
              pending={decide.isPending}
              onConfirm={() => decide.mutate(false)}
            >
              <blockquote className="whitespace-pre-wrap break-words rounded-md border border-border bg-muted p-3">{note.trim()}</blockquote>
            </ConfirmDialog>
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
