import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { describeError } from "@/api/client";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { SyncOverview, SyncState, SyncTicketPage, SyncTicketsFilter } from "@/api/types";
import { ListBody } from "@/components/ListBody";
import { PageHeader, PageShell } from "@/components/PageShell";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/States";
import { TabList } from "@/components/Tabs";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { BACK_TO } from "@/lib/routes";
import { useFilterUpdate, useListPaging, useSearchParam } from "@/lib/useSearchParam";
import { RetryFailedDialog } from "./RetryFailedDialog";
import { SYNC_STATE } from "./states";
import { SyncRunSummary } from "./SyncRunSummary";
import { SyncTable } from "./SyncTable";

const REFRESH_MS = 30_000;

type View = "all" | SyncState;
const VIEWS: readonly View[] = ["all", "pending", "failed", "conflict", "synced"];

const viewLabel = (view: View) => (view === "all" ? "Tất cả" : SYNC_STATE[view].label);

const countOf = (overview: SyncOverview, view: View) =>
  view === "all" ? overview.pending + overview.synced + overview.failed + overview.conflict : overview[view];

/** The API filters on one state at a time, so the page opens on what needs a person first. */
function viewNeedingAttention(overview: SyncOverview): View {
  if (overview.failed > 0) return "failed";
  return overview.conflict > 0 ? "conflict" : "all";
}

const EMPTY_TITLE: Record<View, string> = {
  all: "Chưa có ticket nào để đồng bộ.",
  pending: "Không có ticket nào đang chờ.",
  failed: "Không có ticket nào bị lỗi.",
  conflict: "Không có ticket nào xung đột.",
  synced: "Chưa có ticket nào đồng bộ xong.",
};

function useRetryTicket() {
  const queryClient = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: api.retrySync,
    onSuccess: (_, number) => toast.show({ message: `Đã xếp ticket ${number} để thử lại ở lần chạy sau.` }),
    // Also after a refusal: the ticket may have moved on, and the list must say so.
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.sync }),
  });
}

function TicketsOfView({ view }: { view: View }) {
  const paging = useListPaging();
  const filter: SyncTicketsFilter = {
    state: view === "all" ? undefined : view,
    limit: paging.pageSize,
    offset: paging.offset,
  };
  const tickets = useQuery({
    queryKey: queryKeys.syncTickets(filter),
    queryFn: () => api.syncTickets(filter),
    placeholderData: keepRowsOfSameList<SyncTicketPage>(filter),
    refetchInterval: REFRESH_MS,
  });
  const retry = useRetryTicket();
  return (
    <>
      {retry.isError && (
        <p role="alert" className="px-(--page-gutter) py-1 text-sm text-destructive">
          Không thử lại được ticket {retry.variables}. {describeError(retry.error)}
        </p>
      )}
      <ListBody
        list={tickets}
        columns={7}
        paging={paging}
        backTo={BACK_TO.desk}
        empty={<EmptyState title={EMPTY_TITLE[view]} />}
      >
        {(items, busy) => (
          <SyncTable
            items={items}
            busy={busy}
            retrying={retry.isPending ? retry.variables : null}
            onRetry={retry.mutate}
          />
        )}
      </ListBody>
    </>
  );
}

export function SyncPage() {
  const overview = useQuery({
    queryKey: queryKeys.syncOverview,
    queryFn: api.syncOverview,
    refetchInterval: REFRESH_MS,
  });
  const [viewParam] = useSearchParam("state");
  const changeFilter = useFilterUpdate();
  const [confirming, setConfirming] = useState(false);
  // Decided once, when the counts first arrive: a later refresh must not swap the list being read.
  const [openingView, setOpeningView] = useState<View | null>(null);
  const data = overview.data;
  if (data && openingView === null) setOpeningView(viewNeedingAttention(data));
  const view = VIEWS.find((entry) => entry === viewParam) ?? openingView ?? "all";

  return (
    <PageShell fill growOnNarrow>
      <PageHeader
        title="Đồng bộ"
        actions={
          data?.enabled &&
          data.failed > 0 && (
            <Button variant="secondary" onClick={() => setConfirming(true)}>
              Thử lại tất cả ticket lỗi
            </Button>
          )
        }
      >
        {data?.enabled && <SyncRunSummary overview={data} />}
      </PageHeader>
      {overview.isPending && <TableSkeleton columns={7} />}
      {!data && overview.isError && (
        <ErrorState error={overview.error} onRetry={() => void overview.refetch()} backTo={BACK_TO.desk} />
      )}
      {data && !data.enabled && (
        <EmptyState title="Chưa bật đồng bộ." hint="Ticket đang được xử lý trên hệ thống này." />
      )}
      {data?.enabled && (
        <>
          <TabList
            label="Trạng thái đồng bộ"
            prefix="sync"
            tabs={VIEWS.map((id) => ({ id, label: `${viewLabel(id)} (${countOf(data, id)})` }))}
            active={view}
            onChange={(id) => changeFilter({ state: id })}
          />
          <div
            role="tabpanel"
            id="sync-panel"
            aria-labelledby={`sync-tab-${view}`}
            className="flex min-h-0 flex-1 flex-col"
          >
            <TicketsOfView key={view} view={view} />
          </div>
        </>
      )}
      {confirming && data && <RetryFailedDialog failed={data.failed} onClose={() => setConfirming(false)} />}
    </PageShell>
  );
}
