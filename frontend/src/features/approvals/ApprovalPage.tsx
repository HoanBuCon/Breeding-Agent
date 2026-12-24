import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import { AiSummary, RequesterMessages } from "@/components/AiSummary";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { PageShell } from "@/components/PageShell";
import {
  Fact,
  Facts,
  FieldHeading,
  HeaderFact,
  PANEL_SECTION,
  RecordHeader,
  RecordLayout,
} from "@/components/RecordLayout";
import { DetailSkeleton, ErrorState, InlineError } from "@/components/States";
import { ApprovalStatusBadge } from "@/components/TicketBadges";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Textarea } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { focusSection } from "@/lib/focusSection";
import { errorFieldText, formatDateTime } from "@/lib/format";
import {
  approvalDetailLabel,
  approvalStatusLabel,
  decisionNoteText,
  statusLabel,
  verificationLabel,
} from "@/lib/labels";
import { DECISION_NOTE_MAX_CHARS } from "@/lib/limits";
import { BACK_TO } from "@/lib/routes";
import { useUnsavedWarning } from "@/lib/useUnsavedWarning";

const REJECT_NEEDS_REASON = "Hãy nhập lý do từ chối.";
const REJECTION_REASON_ERROR = "invalid_rejection_reason";
const NOTE_HELP = "Người yêu cầu sẽ đọc được lý do từ chối. Ghi chú khi phê duyệt không được gửi cho người yêu cầu.";

export function ApprovalPage() {
  const { number = "" } = useParams();
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const [noteError, setNoteError] = useState<string | null>(null);
  const [confirmingReject, setConfirmingReject] = useState(false);
  const noteField = useRef<HTMLTextAreaElement>(null);
  const toast = useToast();
  const detail = useQuery({ queryKey: queryKeys.approval(number), queryFn: () => api.approval(number) });

  const decide = useMutation({
    mutationFn: (approve: boolean) => api.decide(number, approve, note.trim() || undefined),
    onSuccess: () => toast.show({ message: "Đã ghi quyết định phê duyệt." }),
    onSettled: () => {
      setConfirmingReject(false);
      void queryClient.invalidateQueries({ queryKey: queryKeys.approvals });
      void queryClient.invalidateQueries({ queryKey: queryKeys.me });
    },
  });

  const reject = () => {
    if (note.trim() === "") {
      setNoteError(REJECT_NEEDS_REASON);
      noteField.current?.focus();
      return;
    }
    setConfirmingReject(true);
  };

  const refusal =
    decide.error instanceof ApiError && decide.error.code === REJECTION_REASON_ERROR ? decide.error : null;
  const reasonError = noteError ?? refusal?.message ?? null;
  const approval = detail.data;
  const pending = approval?.status === "pending";
  useUnsavedWarning(pending && !decide.isSuccess && note.trim() !== "");
  const details = Object.entries(approval?.details ?? {});

  if (!approval) {
    return (
      <PageShell>
        {detail.isPending && <DetailSkeleton />}
        {detail.isError && (
          <ErrorState error={detail.error} onRetry={() => void detail.refetch()} backTo={BACK_TO.approvals} />
        )}
      </PageShell>
    );
  }

  const panel = (
    <>
      {pending && !decide.isSuccess && (
        <section aria-labelledby="decision-heading" className={PANEL_SECTION}>
          <h2 id="decision-heading" tabIndex={-1} className="text-sm font-semibold outline-none">
            Quyết định
          </h2>
          <FormField label="Ghi chú quyết định (bắt buộc khi từ chối)" help={NOTE_HELP} error={reasonError}>
            {(control) => (
              <Textarea
                {...control}
                ref={noteField}
                rows={3}
                value={note}
                maxLength={DECISION_NOTE_MAX_CHARS}
                onChange={(e) => {
                  setNote(e.target.value);
                  setNoteError(null);
                  if (refusal) decide.reset();
                }}
              />
            )}
          </FormField>
          <InlineError error={refusal ? null : decide.error} />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button variant="destructive-soft" disabled={decide.isPending} onClick={reject}>
              Từ chối yêu cầu
            </Button>
            <Button loading={decide.isPending} onClick={() => decide.mutate(true)}>
              Phê duyệt yêu cầu
            </Button>
          </div>
        </section>
      )}
      {decide.isSuccess && (
        <p role="status" className={PANEL_SECTION}>
          Đã ghi quyết định: {approvalStatusLabel(decide.data.approval_status)}. Ticket {decide.data.ticket_number} ở
          trạng thái {statusLabel(decide.data.ticket_status).toLowerCase()}.
          {decide.data.manual_ticket_number &&
            ` Chưa cấp quyền: tài khoản đặc quyền, bộ phận IT làm tay theo ticket ${decide.data.manual_ticket_number}.`}
        </p>
      )}
      <section aria-label="Thuộc tính" className={PANEL_SECTION}>
        <Facts>
          <Fact label="Ticket">{approval.ticket_number}</Fact>
          <Fact label="Gửi lúc">{formatDateTime(approval.created_at)}</Fact>
          <Fact label="Hết hạn">{formatDateTime(approval.expires_at)}</Fact>
        </Facts>
        {approval.decision_note && (
          <p className="text-cell">
            <span className="text-muted-foreground">Ghi chú quyết định:</span>{" "}
            {decisionNoteText(approval.decision_note)}
          </p>
        )}
      </section>
    </>
  );

  return (
    <RecordLayout
      header={
        <RecordHeader
          subject={approval.ticket_subject}
          badges={<ApprovalStatusBadge status={approval.status} />}
          facts={
            <>
              <HeaderFact label="Người yêu cầu">
                {approval.requester_name} ({approval.requester_code})
              </HeaderFact>
              <HeaderFact label="Mức xác minh">{verificationLabel(approval.requester_verification)}</HeaderFact>
            </>
          }
          action={
            // On a phone the decision is below the request, so this leads straight to it.
            pending &&
            !decide.isSuccess && (
              <Button
                variant="secondary"
                size="sm"
                className="lg:hidden"
                onClick={() => focusSection("decision-heading")}
              >
                Đến phần quyết định
              </Button>
            )
          }
        />
      }
      panel={panel}
      panelLabel="Quyết định phê duyệt"
    >
      {details.length > 0 && (
        <Facts>
          {details.map(([key, value]) => (
            <Fact key={key} label={approvalDetailLabel(key)}>
              {errorFieldText(value)}
            </Fact>
          ))}
        </Facts>
      )}
      {/* What the person typed beside what the assistant wrote down, so the approver can compare them. */}
      <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-2">
        <RequesterMessages messages={approval.requester_messages} />
        <div>
          <FieldHeading>Lý do của người xin (trợ lý AI ghi lại)</FieldHeading>
          <blockquote className="whitespace-pre-wrap break-words">{approval.justification}</blockquote>
        </div>
      </div>
      <div className="grid grid-cols-1 items-start gap-4 border-t border-border pt-4 xl:grid-cols-2">
        <div>
          <FieldHeading>Mô tả ticket</FieldHeading>
          <p className="whitespace-pre-wrap">{approval.ticket_description}</p>
        </div>
        <AiSummary
          text={approval.ticket_summary}
          label={approval.ticket_summary_label}
          unlessSameAs={approval.ticket_description}
        />
      </div>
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
        <blockquote className="whitespace-pre-wrap break-words rounded-md bg-muted p-2">{note.trim()}</blockquote>
      </ConfirmDialog>
    </RecordLayout>
  );
}
