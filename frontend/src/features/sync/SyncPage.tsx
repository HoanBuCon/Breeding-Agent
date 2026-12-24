import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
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
import { ConflictHistory } from "./ConflictHistory";
import { RetryFailedDialog } from "./RetryFailedDialog";
import { SYNC_STATE } from "./states";
import { SyncRunSummary } from "./SyncRunSummary";
import { SyncTable } from "./SyncTable";

const REFRESH_MS = 30_000;

type TicketView = "all" | SyncState;
/** `history` is what was recorded over time; `conflict` is the tickets held right now. */
type View = TicketView | "history";
const VIEWS: readonly View[] = ["all", "pending", "failed", "conflict", "synced", "skipped", "history"];

function viewLabel(view: View): string {
  if (view === "all") return "Tất cả";
  return view === "history" ? "Lịch sử xung đột" : SYNC_STATE[view].label;
}

function countOf(overview: SyncOverview, view: View): number {
  if (view === "history") return overview.recorded_conflicts;
  if (view !== "all") return overview[view];
  return overview.pending + overview.synced + overview.failed + overview.conflict + overview.skipped;
}

/** Only an installation that switched over has tickets that were left behind. */
const tabsOf = (overview: SyncOverview, active: View) =>
  VIEWS.filter((view) => view !== "skipped" || overview.skipped > 0 || active === "skipped");

/** The API filters on one state at a time, so the page opens on what needs a person first. */
function viewNeedingAttention(overview: SyncOverview): View {
  if (overview.failed > 0) return "failed";
  return overview.conflict > 0 ? "conflict" : "all";
}

const EMPTY_TITLE: Record<TicketView, string> = {
  all: "Chưa có ticket nào để đồng bộ.",
  pending: "Không có ticket nào đang chờ.",
  failed: "Không có ticket nào bị lỗi.",
  conflict: "Không có ticket nào xung đột.",
  synced: "Chưa có ticket nào đồng bộ xong.",
  skipped: "Không có ticket nào được để lại.",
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

const RETRY_BUTTONS = 'button[aria-label^="Thử lại ticket"]';

/**
 * A retried ticket loses its button, and often its row. Focus then moves to the ticket if it is still
 * listed, else to the retry now in its place, else to the tab, so the keyboard user is not thrown back
 * to the start of the page.
 */
function useFocusAfterRetry(view: TicketView, items: SyncTicketPage["items"] | undefined) {
  const pressed = useRef<{ number: string; index: number } | null>(null);
  useEffect(() => {
    const retried = pressed.current;
    const panel = document.getElementById("sync-panel");
    if (!retried || !items || !panel) return;
    const buttons = Array.from(panel.querySelectorAll<HTMLButtonElement>(RETRY_BUTTONS));
    if (buttons.some((button) => button.ariaLabel === `Thử lại ticket ${retried.number}`)) return;
    pressed.current = null;
    if (document.activeElement !== document.body) return;
    const sameTicket = Array.from(panel.querySelectorAll("a")).find((link) => link.textContent === retried.number);
    const next = buttons[Math.min(retried.index, buttons.length - 1)];
    (sameTicket ?? next ?? document.getElementById(`sync-tab-${view}`))?.focus();
  }, [items, view]);
  return (number: string) => {
    const buttons = Array.from(document.querySelectorAll<HTMLButtonElement>(RETRY_BUTTONS));
    const index = buttons.findIndex((button) => button.ariaLabel === `Thử lại ticket ${number}`);
    pressed.current = { number, index: Math.max(index, 0) };
  };
}

function TicketsOfView({ view }: { view: TicketView }) {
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
  const rememberPlace = useFocusAfterRetry(view, tickets.data?.items);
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
            onRetry={(number) => {
              rememberPlace(number);
              retry.mutate(number);
            }}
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
            tabs={tabsOf(data, view).map((id) => ({ id, label: `${viewLabel(id)} (${countOf(data, id)})` }))}
            active={view}
            onChange={(id) => changeFilter({ state: id })}
          />
          <div
            role="tabpanel"
            id="sync-panel"
            aria-labelledby={`sync-tab-${view}`}
            className="flex min-h-0 flex-1 flex-col"
          >
            {view === "history" ? <ConflictHistory /> : <TicketsOfView key={view} view={view} />}
          </div>
        </>
      )}
      {confirming && data && <RetryFailedDialog failed={data.failed} onClose={() => setConfirming(false)} />}
    </PageShell>
  );
}
