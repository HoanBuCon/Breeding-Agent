import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { AiSummary, EventList, FieldHeading, HeaderFact, PageShell, TicketHeader } from "@/components/Shared";
import { DetailSkeleton, ErrorState } from "@/components/States";
import { PriorityBadge, SlaText, StatusBadge } from "@/components/TicketBadges";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { listReturnFrom } from "@/lib/breadcrumb";
import { categoryText, formatDateTime, groupLabel, verificationLabel } from "@/lib/format";
import { useNow } from "@/lib/useNow";
import { CancelTicketDialog } from "./CancelTicketDialog";
import { BACK_TO_LIST } from "./paths";
import { ReopenForm } from "./ReopenForm";

export function MyTicketPage() {
  const { number = "" } = useParams();
  const { state } = useLocation();
  const now = useNow();
  const [reopening, setReopening] = useState(false);
  const [reopened, setReopened] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const back = { ...BACK_TO_LIST, to: listReturnFrom(state, BACK_TO_LIST.to) ?? BACK_TO_LIST.to };
  const ticket = useQuery({ queryKey: ["tickets", "mine", number], queryFn: () => api.myTicket(number) });
  const data = ticket.data;
  const canReopen = Boolean(data?.reopen_until) && new Date(data?.reopen_until ?? 0) > now;
  return (
    <PageShell>
      {ticket.isPending && <DetailSkeleton />}
      {ticket.isError && <ErrorState error={ticket.error} onRetry={() => void ticket.refetch()} backTo={back} />}
      {data && (
        <>
          <TicketHeader
            number={data.number}
            subject={data.subject}
            back={back}
            badges={
              <>
                <StatusBadge status={data.status} />
                <PriorityBadge priority={data.priority} />
              </>
            }
            facts={
              <>
                <HeaderFact label="Hạn SLA">
                  <SlaText status={data.status} due={data.sla_resolve_due} createdAt={data.created_at} breached={data.sla_breached} now={now} />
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
          {reopened && (
            <p role="status" className="mb-4 rounded-md border border-border bg-muted px-3 py-2">
              Đã mở lại ticket. IT sẽ xử lý tiếp và cập nhật vào lịch sử bên dưới.
            </p>
          )}
          {cancelling && <CancelTicketDialog number={data.number} onClose={() => setCancelling(false)} />}
          <div className="flex flex-col gap-4">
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
            <Card>
              <CardContent className="flex flex-col gap-4">
                <div>
                  <FieldHeading>Mô tả</FieldHeading>
                  <p className="whitespace-pre-wrap">{data.description}</p>
                </div>
                <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
                  {data.duplicate_of && (
                    <>
                      <dt className="text-muted-foreground">Trùng với</dt>
                      <dd>
                        <Link to={`/tickets/${data.duplicate_of}`} className="text-primary underline">{data.duplicate_of}</Link>
                      </dd>
                    </>
                  )}
                  <dt className="text-muted-foreground">Phân loại</dt>
                  <dd>{categoryText(data.category, data.subcategory)}</dd>
                  <dt className="text-muted-foreground">Hạn xử lý</dt>
                  <dd className="tabular-nums">{formatDateTime(data.sla_resolve_due)}</dd>
                  <dt className="text-muted-foreground">Tạo lúc</dt>
                  <dd className="tabular-nums">{formatDateTime(data.created_at)}</dd>
                  <dt className="text-muted-foreground">Xác minh người yêu cầu</dt>
                  <dd>{verificationLabel(data.requester_verification)}</dd>
                </dl>
                <AiSummary text={data.agent_summary} label={data.agent_summary_label} unlessSameAs={data.description} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Lịch sử</CardTitle>
              </CardHeader>
              <CardContent>
                <EventList events={data.events} />
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </PageShell>
  );
}
