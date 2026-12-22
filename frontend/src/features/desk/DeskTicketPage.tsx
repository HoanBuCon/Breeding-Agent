import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import type { DeskTicket } from "@/api/types";
import { AiSummary, EventList, FieldHeading, HeaderFact, PageShell, RequesterMessages, TicketHeader } from "@/components/Shared";
import { DetailSkeleton, ErrorState, InlineError } from "@/components/States";
import { PriorityBadge, SlaText, StatusBadge } from "@/components/TicketBadges";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useToast } from "@/components/ui/toast";
import { categoryText, channelLabel, formatDateTime, groupLabel, impactLabel, statusLabel, urgencyLabel, verificationLabel } from "@/lib/format";
import { listReturnFrom } from "@/lib/breadcrumb";
import { useNow } from "@/lib/useNow";
import { DeskActions } from "./DeskActions";
import { nextDeskAction, type NextAction } from "./nextAction";

const QUEUE_PATH = "/desk";

function PrimaryAction({ action, pending, onClaim, onStart }: { action: NextAction; pending: boolean; onClaim: () => void; onStart: () => void }) {
  const run = () => {
    if (action.kind === "claim") onClaim();
    else if (action.kind === "start") onStart();
    else {
      const heading = document.getElementById(action.target);
      // Focus alone scrolls just far enough to show the heading, which leaves its form below the fold.
      heading?.focus({ preventScroll: true });
      heading?.scrollIntoView?.({ block: "start" });
    }
  };
  return (
    <Button loading={pending} onClick={run}>
      {action.label}
    </Button>
  );
}

function Summary({ ticket, back, now, claimPending, startError, onClaim, onStart, claimError }: SummaryProps) {
  const next = nextDeskAction(ticket);
  return (
    <>
      <TicketHeader
        number={ticket.number}
        subject={ticket.subject}
        back={back}
        badges={
          <>
            <StatusBadge status={ticket.status} />
            <PriorityBadge priority={ticket.priority} />
            {!ticket.priority_confirmed && <Badge tone="warning">Ưu tiên chưa xác nhận</Badge>}
          </>
        }
        facts={
          <>
            <HeaderFact label="Hạn SLA">
              <SlaText status={ticket.status} due={ticket.sla_resolve_due} createdAt={ticket.created_at} breached={ticket.sla_breached} now={now} />
            </HeaderFact>
            <HeaderFact label="Người yêu cầu">
              {ticket.requester_name ?? "Chưa xác định"} {ticket.requester_code && `(${ticket.requester_code})`}
            </HeaderFact>
            <HeaderFact label="Người xử lý">{ticket.assignee_name ?? "Chưa nhận"}</HeaderFact>
          </>
        }
        action={next && <PrimaryAction action={next} pending={claimPending} onClaim={onClaim} onStart={onStart} />}
      />
      <InlineError error={next?.kind === "claim" ? claimError : startError} />
    </>
  );
}

interface SummaryProps {
  ticket: DeskTicket;
  back: { to: string; label: string };
  now: Date;
  claimPending: boolean;
  claimError: unknown;
  startError: unknown;
  onClaim: () => void;
  onStart: () => void;
}

export function DeskTicketPage() {
  const { number = "" } = useParams();
  const { state } = useLocation();
  const queryClient = useQueryClient();
  const now = useNow();
  const toast = useToast();
  const back = { to: listReturnFrom(state, QUEUE_PATH) ?? QUEUE_PATH, label: "Về hàng đợi" };
  const detail = useQuery({ queryKey: ["desk", "ticket", number], queryFn: () => api.deskTicket(number) });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["desk"] });
  };
  const claim = useMutation({
    mutationFn: () => api.deskClaim(number),
    onSuccess: () => {
      toast.show({ message: `Đã nhận ticket ${number}.` });
      refresh();
    },
  });
  const start = useMutation({
    mutationFn: () => api.deskChangeStatus(number, "in_progress"),
    onSuccess: () => {
      toast.show({ message: `Đã chuyển ticket ${number} sang trạng thái ${statusLabel("in_progress").toLowerCase()}.` });
      refresh();
    },
  });
  const ticket = detail.data;

  return (
    <PageShell>
      {detail.isPending && <DetailSkeleton />}
      {detail.isError && <ErrorState error={detail.error} onRetry={() => void detail.refetch()} backTo={back} />}
      {ticket && (
        <>
          <Summary
            ticket={ticket}
            back={back}
            now={now}
            claimPending={claim.isPending || start.isPending}
            claimError={claim.error}
            startError={start.error}
            onClaim={() => claim.mutate()}
            onStart={() => start.mutate()}
          />
          <div className="flex flex-col gap-4">
            <Card>
              <CardContent className="flex flex-col gap-4">
                <RequesterMessages messages={ticket.requester_messages} />
                <div>
                  <FieldHeading>Mô tả</FieldHeading>
                  <p className="whitespace-pre-wrap">{ticket.description}</p>
                </div>
                <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
                  <dt className="text-muted-foreground">Mức xác minh</dt>
                  <dd>{verificationLabel(ticket.requester_verification)}</dd>
                  <dt className="text-muted-foreground">Phân loại</dt>
                  <dd>
                    {categoryText(ticket.category, ticket.subcategory)} · tác động: {impactLabel(ticket.impact).toLowerCase()} · mức khẩn: {urgencyLabel(ticket.urgency).toLowerCase()}
                  </dd>
                  <dt className="text-muted-foreground">Nhóm xử lý</dt>
                  <dd>{groupLabel(ticket.assigned_group)}</dd>
                  <dt className="text-muted-foreground">Hạn phản hồi</dt>
                  <dd className="tabular-nums">{formatDateTime(ticket.sla_response_due)}</dd>
                  <dt className="text-muted-foreground">Hạn xử lý</dt>
                  <dd className="tabular-nums">{formatDateTime(ticket.sla_resolve_due)}</dd>
                  <dt className="text-muted-foreground">Kênh</dt>
                  <dd>{channelLabel(ticket.channel)}</dd>
                  {ticket.parent_number && (
                    <>
                      <dt className="text-muted-foreground">Trùng với</dt>
                      <dd>
                        <Link to={`${QUEUE_PATH}/${ticket.parent_number}`} className="text-primary underline">{ticket.parent_number}</Link>
                      </dd>
                    </>
                  )}
                  {ticket.duplicate_numbers.length > 0 && (
                    <>
                      <dt className="text-muted-foreground">Ticket trùng</dt>
                      <dd className="flex flex-wrap gap-x-3">
                        {ticket.duplicate_numbers.map((duplicate) => (
                          <Link key={duplicate} to={`${QUEUE_PATH}/${duplicate}`} className="text-primary underline">{duplicate}</Link>
                        ))}
                      </dd>
                    </>
                  )}
                </dl>
                <AiSummary text={ticket.agent_summary} label={ticket.agent_summary_label} unlessSameAs={ticket.description} />
              </CardContent>
            </Card>
            <DeskActions key={ticket.number} ticket={ticket} claim={claim} onDone={refresh} />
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
