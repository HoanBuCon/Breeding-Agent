import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { TraceDetail } from "@/api/types";
import { PageHeader, PageShell } from "@/components/PageShell";
import { Pager } from "@/components/Pager";
import { HeaderFact } from "@/components/RecordLayout";
import { DetailSkeleton, ErrorState } from "@/components/States";
import { Button } from "@/components/ui/button";
import { listReturnFrom } from "@/lib/breadcrumb";
import { formatDateTime } from "@/lib/format";
import { categoryLabel, priorityLabel, statusLabel } from "@/lib/labels";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { deskTicketPath, ROUTES } from "@/lib/routes";
import { useListPaging } from "@/lib/useSearchParam";
import { IdentityBadge, identityText } from "./Identity";
import { conversationStatusLabel, formatCost, formatCount } from "./labels";
import { TimelineEntry } from "./TraceTimeline";

function Summary({ trace }: { trace: TraceDetail }) {
  const { summary } = trace;
  return (
    <section
      aria-label="Tổng hợp hội thoại"
      className="flex flex-col gap-1 border-b border-border px-(--page-gutter) pb-2 text-cell"
    >
      <div className="flex flex-wrap items-center gap-2">
        <IdentityBadge identity={trace.identity} />
        <span className="break-words">{identityText(trace.identity)}</span>
      </div>
      <dl className="flex flex-wrap gap-x-4 gap-y-1">
        <HeaderFact label="Bắt đầu">{formatDateTime(trace.started_at)}</HeaderFact>
        <HeaderFact label="Trạng thái">{conversationStatusLabel(trace.status)}</HeaderFact>
        <HeaderFact label="Cấu hình">{trace.agent_config}</HeaderFact>
        <HeaderFact label="Số lượt">{formatCount(summary.turns)}</HeaderFact>
        <HeaderFact label="Lời gọi công cụ">{formatCount(summary.tool_calls)}</HeaderFact>
        <HeaderFact label="Bị chặn">{formatCount(summary.blocked_calls)}</HeaderFact>
        <HeaderFact label="Lời gọi LLM">{formatCount(summary.llm_calls)}</HeaderFact>
        <HeaderFact label="Token vào/ra">
          {formatCount(summary.prompt_tokens)} / {formatCount(summary.completion_tokens)}
        </HeaderFact>
        <HeaderFact label="Chi phí">{formatCost(summary.cost_usd, summary.unpriced_calls)}</HeaderFact>
      </dl>
      {trace.tickets.length > 0 && (
        <ul aria-label="Ticket phát sinh" className="flex flex-col gap-1">
          {trace.tickets.map((ticket) => (
            <li key={ticket.number} className="flex flex-wrap gap-x-3">
              <Link to={deskTicketPath(ticket.number)} className="font-medium tabular-nums hover:underline">
                {ticket.number}
              </Link>
              <span>{categoryLabel(ticket.category)}</span>
              <span>{statusLabel(ticket.status)}</span>
              {ticket.priority && <span>{priorityLabel(ticket.priority)}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function TraceDetailPage() {
  const { publicId = "" } = useParams();
  const back = listReturnFrom(useLocation().state, ROUTES.trace) ?? ROUTES.trace;
  const { page, pageSize, offset, goToPage, setPageSize } = useListPaging();
  const request = { publicId, limit: pageSize, offset };
  const query = useQuery({
    queryKey: queryKeys.traceDetail(request),
    queryFn: () => api.traceGet(publicId, { limit: pageSize, offset }),
    placeholderData: keepRowsOfSameList<TraceDetail>(request),
  });
  const trace = query.data;
  const cut = trace && trace.total_turns > trace.turns.length;

  return (
    <PageShell>
      <PageHeader
        title="Trace hội thoại"
        actions={
          <Button asChild variant="secondary">
            <Link to={back}>
              <ArrowLeft className="size-4" aria-hidden />
              Danh sách hội thoại
            </Link>
          </Button>
        }
      >
        <p className="break-all text-cell text-muted-foreground">Mã hội thoại: {publicId}</p>
      </PageHeader>
      {query.isPending && <DetailSkeleton />}
      {query.isError && (
        <ErrorState
          error={query.error}
          onRetry={() => void query.refetch()}
          backTo={{ to: back, label: "Về danh sách" }}
        />
      )}
      {trace && (
        <>
          <Summary trace={trace} />
          {cut && (
            <p role="status" className="bg-muted px-(--page-gutter) py-2">
              Hội thoại dài: trang này chỉ hiện {formatCount(trace.turns.length)} trong {formatCount(trace.total_turns)}{" "}
              lượt. Chuyển trang ở cuối để xem phần còn lại.
            </p>
          )}
          {trace.total_turns === 0 && (
            <p className="px-(--page-gutter) py-2 text-muted-foreground">Hội thoại chưa có nội dung.</p>
          )}
          {trace.turns.map((turn) => (
            <section key={turn.number} aria-labelledby={`turn-${turn.number}`}>
              <h2
                id={`turn-${turn.number}`}
                className="border-b border-border bg-chrome px-(--page-gutter) py-1 text-cell font-semibold"
              >
                {turn.number === 0 ? "Trước tin nhắn đầu tiên" : `Lượt ${turn.number}`}
              </h2>
              <ol className="px-(--page-gutter)">
                {turn.items.map((item, index) => (
                  <TimelineEntry key={index} item={item} />
                ))}
              </ol>
            </section>
          ))}
          <Pager
            page={page}
            pageSize={pageSize}
            total={trace.total_turns}
            onPageChange={goToPage}
            onPageSizeChange={setPageSize}
            loading={query.isPlaceholderData}
          />
        </>
      )}
    </PageShell>
  );
}
