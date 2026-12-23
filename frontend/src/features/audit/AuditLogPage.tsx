import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useRef } from "react";
import { api, auditExportUrl } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { AuditFilter, AuditPage } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { FilterPanel } from "@/components/FilterPanel";
import { ListBody, emptinessOf } from "@/components/ListBody";
import { PageHeader, PageShell } from "@/components/PageShell";
import { EmptyState } from "@/components/States";
import { Button } from "@/components/ui/button";
import { EXPORT_MAX_ROWS } from "@/lib/limits";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { BACK_TO } from "@/lib/routes";
import { useClearFilters, useFilterUpdate, useListPaging, useSearchParamValues } from "@/lib/useSearchParam";
import { AuditFilterBar } from "./AuditFilterBar";
import { AuditTable } from "./AuditTable";
import { auditQuery, chipsOf, FILTER_PARAMS, type FilterName, type FilterValues } from "./filters";

const ASCENDING = "asc";

export function AuditLogPage() {
  const values: FilterValues = useSearchParamValues(FILTER_PARAMS);
  const { order: orderParam } = useSearchParamValues(["order"]);
  const order = orderParam === ASCENDING ? "asc" : "desc";
  const paging = useListPaging();
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const firstControl = useRef<HTMLInputElement>(null);

  const query = auditQuery(values);
  const filter: AuditFilter = { ...query, order, limit: paging.pageSize, offset: paging.offset };
  const log = useQuery({
    queryKey: queryKeys.auditLog(filter),
    queryFn: () => api.auditList(filter),
    placeholderData: keepRowsOfSameList<AuditPage>(filter),
  });
  const chips = chipsOf(values);
  const filtered = chips.length > 0;
  const { nothingYet, noMatch } = emptinessOf(log, filtered);
  const exportUrl = auditExportUrl({ ...query, order });

  return (
    <PageShell fill growOnNarrow>
      <PageHeader
        title="Nhật ký kiểm toán"
        description="Mọi thay đổi dữ liệu và mọi lần bị từ chối, kể cả do trợ lý AI thực hiện. Nhật ký chỉ ghi thêm, không sửa hay xóa được."
        actions={
          !nothingYet && (
            <>
              <span id="audit-export-note" className="text-xs text-muted-foreground">
                Theo bộ lọc hiện tại, tối đa {EXPORT_MAX_ROWS.toLocaleString("vi-VN")} dòng.
              </span>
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
        {!nothingYet && (
          <FilterPanel active={chips.length}>
            <AuditFilterBar
              values={values}
              firstControl={firstControl}
              onChange={(name: FilterName, value) => changeFilter({ [name]: value })}
            />
          </FilterPanel>
        )}
      </PageHeader>
      {!nothingYet && (
        <FilterChips
          chips={chips}
          onRemove={(id) => changeFilter({ [id]: "" })}
          onClear={clearFilters}
          fallbackFocus={firstControl}
          hideClearAll={noMatch}
          className="px-(--page-gutter) pb-2"
        />
      )}
      <ListBody
        list={log}
        columns={9}
        paging={paging}
        filters={{ active: filtered, subject: "bản ghi", onClear: clearFilters }}
        backTo={BACK_TO.desk}
        empty={<EmptyState title="Nhật ký còn trống." hint="Chưa có thao tác nào được ghi lại." />}
      >
        {(items, busy) => (
          <AuditTable
            items={items}
            busy={busy}
            order={order}
            onToggleOrder={() => changeFilter({ order: order === "asc" ? "" : ASCENDING })}
          />
        )}
      </ListBody>
    </PageShell>
  );
}
