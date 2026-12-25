import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { DeskTicket } from "@/api/types";
import { AiSummary } from "@/components/AiSummary";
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
import { PriorityBadge, SlaText, StatusBadge } from "@/components/TicketBadges";
import { EventList } from "@/components/TicketEvents";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { formatDateTime } from "@/lib/format";
import {
  categoryText,
  channelLabel,
  groupLabel,
  impactLabel,
  statusLabel,
  urgencyLabel,
  verificationLabel,
} from "@/lib/labels";
import { listReturnFrom } from "@/lib/breadcrumb";
import { focusSection } from "@/lib/focusSection";
import { deskTicketPath, ROUTES } from "@/lib/routes";
import { webAddress } from "@/lib/safeLinks";
import { useNow } from "@/lib/useNow";
import { DeskActions } from "./DeskActions";
import { DeviceSection } from "./DeviceSection";
import { NoteForm } from "./NoteForm";
import { nextDeskAction, type NextAction } from "./nextAction";
import { RequesterWords } from "./RequesterWords";
import { EXTERNAL_DESK_NOTICE, useExternalDesk } from "./externalDesk";

function PrimaryAction({
  action,
  pending,
  onClaim,
  onStart,
}: {
  action: NextAction;
  pending: boolean;
  onClaim: () => void;
  onStart: () => void;
}) {
  const run = () => {
    if (action.kind === "claim") onClaim();
    else if (action.kind === "start") onStart();
    else focusSection(action.target);
  };
  return (
    <Button loading={pending} onClick={run}>
      {action.label}
    </Button>
  );
}

function Summary({ ticket, now, readOnly, claimPending, startError, onClaim, onStart, claimError }: SummaryProps) {
  const next = readOnly ? null : nextDeskAction(ticket);
  return (
    <RecordHeader
      subject={ticket.subject}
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
            <SlaText
              status={ticket.status}
              due={ticket.sla_resolve_due}
              createdAt={ticket.created_at}
              breached={ticket.sla_breached}
              now={now}
            />
          </HeaderFact>
          <HeaderFact label="Người yêu cầu">
            {ticket.requester_name ?? "Chưa xác định"} {ticket.requester_code && `(${ticket.requester_code})`}
          </HeaderFact>
          <HeaderFact label="Người xử lý">
            {ticket.assignee_name ?? ticket.external_assignee_name ?? "Chưa nhận"}
          </HeaderFact>
        </>
      }
      action={
        next && (
          <>
            <InlineError error={next.kind === "claim" ? claimError : startError} />
            <PrimaryAction action={next} pending={claimPending} onClaim={onClaim} onStart={onStart} />
          </>
        )
      }
    />
  );
}

interface SummaryProps {
  ticket: DeskTicket;
  now: Date;
  readOnly: boolean;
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
  const readOnly = useExternalDesk();
  const back = { to: listReturnFrom(state, ROUTES.desk) ?? ROUTES.desk, label: "Về hàng đợi" };
  const detail = useQuery({ queryKey: queryKeys.deskTicket(number), queryFn: () => api.deskTicket(number) });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.desk });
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
      toast.show({
        message: `Đã chuyển ticket ${number} sang trạng thái ${statusLabel("in_progress").toLowerCase()}.`,
      });
      refresh();
    },
  });
  const ticket = detail.data;

  if (!ticket) {
    return (
      <PageShell>
        {detail.isPending && <DetailSkeleton />}
        {detail.isError && <ErrorState error={detail.error} onRetry={() => void detail.refetch()} backTo={back} />}
      </PageShell>
    );
  }
  const header = (
    <Summary
      ticket={ticket}
      now={now}
      readOnly={readOnly}
      claimPending={claim.isPending || start.isPending}
      claimError={claim.error}
      startError={start.error}
      onClaim={() => claim.mutate()}
      onStart={() => start.mutate()}
    />
  );
  const externalUrl = webAddress(ticket.external_url);
  return (
    <RecordLayout
      header={header}
      panelLabel={readOnly ? "Thuộc tính" : "Thao tác và thuộc tính"}
      panel={
        readOnly ? (
          <section className={PANEL_SECTION} aria-label="Thuộc tính">
            <Properties ticket={ticket} />
          </section>
        ) : (
          <DeskActions
            key={ticket.number}
            ticket={ticket}
            claim={claim}
            onDone={refresh}
            properties={<Properties ticket={ticket} />}
          />
        )
      }
      activity={
        <div className="flex flex-col gap-3 border-t border-border pt-4">
          <FieldHeading>Lịch sử và ghi chú nội bộ</FieldHeading>
          <EventList events={ticket.events} />
          {!readOnly && <NoteForm key={ticket.number} number={ticket.number} onDone={refresh} />}
        </div>
      }
    >
      {readOnly && (
        <p className="rounded-md bg-muted px-3 py-2">
          {EXTERNAL_DESK_NOTICE}{" "}
          {externalUrl && (
            <a href={externalUrl} target="_blank" rel="noopener noreferrer" className="link">
              Mở ticket ở hệ thống bên ngoài (tab mới)
            </a>
          )}
        </p>
      )}
      <div>
        <FieldHeading>Mô tả</FieldHeading>
        <p className="max-w-3xl whitespace-pre-wrap">{ticket.description}</p>
      </div>
      <RequesterWords ticket={ticket} />
      <AiSummary text={ticket.agent_summary} label={ticket.agent_summary_label} unlessSameAs={ticket.description} />
      <DeviceSection key={ticket.number} ticket={ticket} onChanged={refresh} />
    </RecordLayout>
  );
}

function TicketLink({ number }: { number: string }) {
  return (
    <Link to={deskTicketPath(number)} className="link">
      {number}
    </Link>
  );
}

function Properties({ ticket }: { ticket: DeskTicket }) {
  return (
    <Facts>
      <Fact label="Phân loại">{categoryText(ticket.category, ticket.subcategory)}</Fact>
      <Fact label="Tác động">{impactLabel(ticket.impact)}</Fact>
      <Fact label="Mức khẩn">{urgencyLabel(ticket.urgency)}</Fact>
      <Fact label="Nhóm xử lý">{groupLabel(ticket.assigned_group)}</Fact>
      {ticket.external_assignee_name && <Fact label="Người xử lý bên ngoài">{ticket.external_assignee_name}</Fact>}
      <Fact label="Mức xác minh">{verificationLabel(ticket.requester_verification)}</Fact>
      <Fact label="Hạn phản hồi">{formatDateTime(ticket.sla_response_due)}</Fact>
      <Fact label="Hạn xử lý">{formatDateTime(ticket.sla_resolve_due)}</Fact>
      <Fact label="Kênh">{channelLabel(ticket.channel)}</Fact>
      {ticket.parent_number && (
        <Fact label="Trùng với">
          <TicketLink number={ticket.parent_number} />
        </Fact>
      )}
      {ticket.duplicate_numbers.length > 0 && (
        <Fact label="Ticket trùng">
          <span className="flex flex-wrap gap-x-3">
            {ticket.duplicate_numbers.map((duplicate) => (
              <TicketLink key={duplicate} number={duplicate} />
            ))}
          </span>
        </Fact>
      )}
    </Facts>
  );
}
