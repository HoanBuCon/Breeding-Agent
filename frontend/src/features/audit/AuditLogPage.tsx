import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useRef } from "react";
import { api, auditExportUrl } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { AuditFilter, AuditPage } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { Pager } from "@/components/Pager";
import { FilterPanel, PageHeader, PageShell } from "@/components/Shared";
import { EmptyState, ErrorState, NoMatchState, TableSkeleton } from "@/components/States";
import { Button } from "@/components/ui/button";
import { EXPORT_MAX_ROWS } from "@/lib/limits";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { BACK_TO } from "@/lib/routes";
import { useClearFilters, useFilterUpdate, usePage, usePageSize, useSearchParamValues } from "@/lib/useSearchParam";
import { AuditFilterBar } from "./AuditFilterBar";
import { AuditTable } from "./AuditTable";
import { auditQuery, chipsOf, FILTER_PARAMS, type FilterName, type FilterValues } from "./filters";

const ASCENDING = "asc";

export function AuditLogPage() {
  const values: FilterValues = useSearchParamValues(FILTER_PARAMS);
  const { order: orderParam } = useSearchParamValues(["order"]);
  const order = orderParam === ASCENDING ? "asc" : "desc";
  const { pageSize, setPageSize } = usePageSize();
  const { page, offset, goToPage } = usePage(pageSize);
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const firstControl = useRef<HTMLInputElement>(null);

  const query = auditQuery(values);
  const filter: AuditFilter = { ...query, order, limit: pageSize, offset };
  const log = useQuery({
    queryKey: queryKeys.auditLog(filter),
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
    <PageShell fill growOnNarrow>
      <PageHeader
        title="Nhật ký kiểm toán"
        description="Mọi thay đổi dữ liệu và mọi lần bị từ chối, kể cả do trợ lý AI thực hiện. Nhật ký chỉ ghi thêm, không sửa hay xóa được."
        actions={
          !hasNothingYet && (
            <>
              <span id="audit-export-note" className="text-xs text-muted-foreground">Theo bộ lọc hiện tại, tối đa {EXPORT_MAX_ROWS.toLocaleString("vi-VN")} dòng.</span>
              <Button asChild variant="secondary">
                <a href={exportUrl} download aria-describedby="audit-export-note">
                  <Download className="size-4" aria-hidden />
                  Tải CSV
                </a>
              </Button>
            </>
          )
        }
      >
        {!hasNothingYet && (
          <FilterPanel active={chips.length}>
            <AuditFilterBar values={values} firstControl={firstControl} onChange={(name: FilterName, value) => changeFilter({ [name]: value })} />
          </FilterPanel>
        )}
      </PageHeader>
      {!hasNothingYet && (
        <FilterChips chips={chips} onRemove={(id) => changeFilter({ [id]: "" })} onClear={clearFilters} fallbackFocus={firstControl} hideClearAll={noMatch} className="px-(--page-gutter) pb-2" />
      )}
      {log.isPending && <TableSkeleton columns={9} />}
      {log.isError && <ErrorState error={log.error} onRetry={() => void log.refetch()} backTo={BACK_TO.desk} />}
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
        <Pager page={page} pageSize={pageSize} total={total} onPageChange={goToPage} onPageSizeChange={setPageSize} loading={log.isPlaceholderData} className="mt-auto" />
      )}
    </PageShell>
  );
}
