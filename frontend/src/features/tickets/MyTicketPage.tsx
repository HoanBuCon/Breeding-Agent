import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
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
import { DetailSkeleton, ErrorState } from "@/components/States";
import { PriorityBadge, SlaText, StatusBadge } from "@/components/TicketBadges";
import { EventList } from "@/components/TicketEvents";
import { Button } from "@/components/ui/button";
import { listReturnFrom } from "@/lib/breadcrumb";
import { formatDateTime } from "@/lib/format";
import { categoryText, groupLabel, verificationLabel } from "@/lib/labels";
import { BACK_TO, ticketPath } from "@/lib/routes";
import { useNow } from "@/lib/useNow";
import { CancelTicketDialog } from "./CancelTicketDialog";
import { ReopenForm } from "./ReopenForm";
import { ReplyForm } from "./ReplyForm";

export function MyTicketPage() {
  const { number = "" } = useParams();
  const { state } = useLocation();
  const now = useNow();
  const [reopening, setReopening] = useState(false);
  const [reopened, setReopened] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const back = { ...BACK_TO.tickets, to: listReturnFrom(state, BACK_TO.tickets.to) ?? BACK_TO.tickets.to };
  const ticket = useQuery({ queryKey: queryKeys.myTicket(number), queryFn: () => api.myTicket(number) });
  const data = ticket.data;
  const canReopen = Boolean(data?.reopen_until) && new Date(data?.reopen_until ?? 0) > now;
  if (!data) {
    return (
      <PageShell>
        {ticket.isPending && <DetailSkeleton />}
        {ticket.isError && <ErrorState error={ticket.error} onRetry={() => void ticket.refetch()} backTo={back} />}
      </PageShell>
    );
  }
  const header = (
    <RecordHeader
      subject={data.subject}
      badges={
        <>
          <StatusBadge status={data.status} />
          <PriorityBadge priority={data.priority} />
        </>
      }
      facts={
        <>
          <HeaderFact label="Hạn SLA">
            <SlaText
              status={data.status}
              due={data.sla_resolve_due}
              createdAt={data.created_at}
              breached={data.sla_breached}
              now={now}
            />
          </HeaderFact>
          <HeaderFact label="Nhóm xử lý">{groupLabel(data.assigned_group)}</HeaderFact>
        </>
      }
      action={
        canReopen && !reopening ? (
          <Button onClick={() => setReopening(true)}>Mở lại ticket</Button>
        ) : data.can_cancel ? (
          <Button variant="destructive" onClick={() => setCancelling(true)}>
            Hủy ticket
          </Button>
        ) : undefined
      }
    />
  );
  const panel = (
    <section className={PANEL_SECTION} aria-label="Thuộc tính">
      <Facts>
        {data.duplicate_of && (
          <Fact label="Trùng với">
            <Link to={ticketPath(data.duplicate_of)} className="link">
              {data.duplicate_of}
            </Link>
          </Fact>
        )}
        <Fact label="Phân loại">{categoryText(data.category, data.subcategory)}</Fact>
        <Fact label="Hạn xử lý">{formatDateTime(data.sla_resolve_due)}</Fact>
        <Fact label="Tạo lúc">{formatDateTime(data.created_at)}</Fact>
        <Fact label="Xác minh người yêu cầu">{verificationLabel(data.requester_verification)}</Fact>
      </Facts>
    </section>
  );
  return (
    <RecordLayout header={header} panel={panel} panelLabel="Thông tin ticket">
      {reopened && (
        <p role="status" className="rounded-md bg-muted px-3 py-2">
          Đã mở lại ticket. IT sẽ xử lý tiếp và cập nhật vào lịch sử bên dưới.
        </p>
      )}
      {cancelling && <CancelTicketDialog number={data.number} onClose={() => setCancelling(false)} />}
      {canReopen && reopening && data.reopen_until && (
        <ReopenForm
          number={data.number}
          until={data.reopen_until}
          onCancel={() => setReopening(false)}
          onReopened={() => {
            setReopening(false);
            setReopened(true);
          }}
        />
      )}
      <div>
        <FieldHeading>Mô tả</FieldHeading>
        <p className="max-w-3xl whitespace-pre-wrap">{data.description}</p>
      </div>
      <AiSummary text={data.agent_summary} label={data.agent_summary_label} unlessSameAs={data.description} />
      <ReplyForm
        key={data.number}
        number={data.number}
        open={data.can_reply}
        awaited={data.status === "pending_user"}
      />
      <div>
        <FieldHeading>Lịch sử</FieldHeading>
        <EventList events={data.events} />
      </div>
    </RecordLayout>
  );
}
