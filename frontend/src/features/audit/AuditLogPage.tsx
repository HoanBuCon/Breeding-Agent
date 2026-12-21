import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useRef, type ReactNode } from "react";
import { api, auditExportUrl } from "@/api/endpoints";
import type { AuditFilter } from "@/api/endpoints";
import type { AuditPage } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { Pager } from "@/components/Pager";
import { PageShell } from "@/components/Shared";
import { EmptyState, ErrorState, NoMatchState, TableSkeleton } from "@/components/States";
import { Button } from "@/components/ui/button";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { NARROW_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { useClearFilters, useFilterUpdate, usePage, usePageSize, useSearchParamValues } from "@/lib/useSearchParam";
import { AuditFilterBar } from "./AuditFilterBar";
import { AuditTable } from "./AuditTable";
import { auditQuery, chipsOf, FILTER_PARAMS, type FilterName, type FilterValues } from "./filters";

const BACK_TO_QUEUE = { to: "/desk", label: "Về hàng đợi" };
/** The server's cap for one download (MAX_EXPORT_ROWS in services/audit_viewer.py). */
const EXPORT_ROW_CAP = "10.000";
const ASCENDING = "asc";

/** Ten controls would fill a phone screen and push the table out of view, so there they sit behind one summary. */
function FilterBlock({ narrow, filtered, children }: { narrow: boolean; filtered: boolean; children: ReactNode }) {
  if (!narrow) return children;
  return (
    <details open={filtered} className="mb-3 shrink-0">
      <summary className="mb-2 cursor-pointer font-medium">Bộ lọc</summary>
      {children}
    </details>
  );
}

export function AuditLogPage() {
  const values: FilterValues = useSearchParamValues(FILTER_PARAMS);
  const { order: orderParam } = useSearchParamValues(["order"]);
  const order = orderParam === ASCENDING ? "asc" : "desc";
  const { pageSize, setPageSize } = usePageSize();
  const { page, offset, goToPage } = usePage(pageSize);
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const firstControl = useRef<HTMLInputElement>(null);
  const narrow = useMediaQuery(NARROW_QUERY);

  const query = auditQuery(values);
  const filter: AuditFilter = { ...query, order, limit: pageSize, offset };
  const log = useQuery({
    queryKey: ["audit", filter],
    queryFn: () => api.auditList(filter),
    placeholderData: keepRowsOfSameList<AuditPage>(filter),
  });
  const chips = chipsOf(values);
  const filtered = chips.length > 0;
  const total = log.data?.total ?? 0;
  const items = log.data?.items ?? [];
  const hasNothingYet = log.isSuccess && total === 0 && !filtered;
  const noMatch = log.isSuccess && total === 0 && filtered;
  const exportUrl = auditExportUrl({ ...query, order });

  return (
    <PageShell title="Nhật ký kiểm toán" wide fill growOnNarrow>
      <p className="mb-3 shrink-0 text-muted-foreground">
        Mọi thay đổi dữ liệu và mọi lần bị từ chối, kể cả do trợ lý AI thực hiện. Nhật ký chỉ ghi thêm, không sửa hay xóa được.
      </p>
      {!hasNothingYet && (
        <>
          <FilterBlock narrow={narrow} filtered={filtered}>
            <AuditFilterBar values={values} firstControl={firstControl} onChange={(name: FilterName, value) => changeFilter({ [name]: value })} />
          </FilterBlock>
          <div className="mb-3 flex shrink-0 flex-wrap items-center gap-3">
            <FilterChips chips={chips} onRemove={(id) => changeFilter({ [id]: "" })} onClear={clearFilters} fallbackFocus={firstControl} hideClearAll={noMatch} />
            <Button asChild variant="outline" size="sm" className="ml-auto">
              <a href={exportUrl} download>
                <Download className="size-4" aria-hidden />
                Tải CSV
              </a>
            </Button>
            <span className="text-xs text-muted-foreground">Theo bộ lọc hiện tại, tối đa {EXPORT_ROW_CAP} dòng.</span>
          </div>
        </>
      )}
      {log.isPending && <TableSkeleton columns={9} />}
      {log.isError && <ErrorState error={log.error} onRetry={() => void log.refetch()} backTo={BACK_TO_QUEUE} />}
      {noMatch && <NoMatchState subject="bản ghi" onClear={clearFilters} />}
      {hasNothingYet && <EmptyState title="Nhật ký còn trống." hint="Chưa có thao tác nào được ghi lại." />}
      {items.length > 0 && (
        <AuditTable
          items={items}
          busy={log.isPlaceholderData}
          order={order}
          onToggleOrder={() => changeFilter({ order: order === "asc" ? "" : ASCENDING })}
        />
      )}
      {log.isSuccess && (
        <Pager page={page} pageSize={pageSize} total={total} onPageChange={goToPage} onPageSizeChange={setPageSize} loading={log.isPlaceholderData} />
      )}
    </PageShell>
  );
}
