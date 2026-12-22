import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api, type SecurityHoldsFilter } from "@/api/endpoints";
import type { SecurityHold, SecurityHoldPage } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { Pager } from "@/components/Pager";
import { PageShell } from "@/components/Shared";
import { EmptyState, ErrorState, NoMatchState, TableSkeleton } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { useClearFilters, useFilterUpdate, usePage, usePageSize, useSearchParamValues } from "@/lib/useSearchParam";
import { ReleaseHoldDialog } from "./ReleaseHoldDialog";

const BACK_TO_QUEUE = { to: "/desk", label: "Về hàng đợi" };
const FILTER_PARAMS = ["q"] as const;
/** The server's cap for the search text (MAX_SEARCH_CHARS in api/routers/desk.py). */
const SEARCH_MAX_CHARS = 100;
const WIDE_ONLY = "max-md:hidden";

function HoldsTable({ items, busy, onRelease }: { items: SecurityHold[]; busy: boolean; onRelease: (account: SecurityHold) => void }) {
  return (
    <Table label="Tài khoản đang bị giữ vì lý do bảo mật" busy={busy}>
      <thead>
        <tr>
          <TableHead>Mã nhân viên</TableHead>
          <TableHead>Họ tên</TableHead>
          <TableHead className={WIDE_ONLY}>Phòng ban</TableHead>
          <TableHead className={WIDE_ONLY}>Chức danh</TableHead>
          <TableHead className={WIDE_ONLY}>Tên đăng nhập</TableHead>
          <TableHead className={WIDE_ONLY}>Đặc quyền</TableHead>
          <TableHead>Thao tác</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((account) => (
          <TableRow key={account.employee_code}>
            <TableCell className="tabular-nums">{account.employee_code}</TableCell>
            <TableCell>
              {account.full_name}
              <span className="block text-xs text-muted-foreground md:hidden">
                {account.department_name}
                {account.is_privileged ? ", tài khoản đặc quyền" : ""}
              </span>
            </TableCell>
            <TableCell className={WIDE_ONLY}>{account.department_name}</TableCell>
            <TableCell className={WIDE_ONLY}>{account.title}</TableCell>
            <TableCell className={WIDE_ONLY}>{account.username}</TableCell>
            <TableCell className={WIDE_ONLY}>{account.is_privileged ? "Có" : "Không"}</TableCell>
            <TableCell>
              <Button variant="outline" size="sm" aria-label={`Mở khóa tài khoản ${account.employee_code}`} onClick={() => onRelease(account)}>
                Mở khóa
              </Button>
            </TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}

export function SecurityHoldsPage() {
  const { q } = useSearchParamValues(FILTER_PARAMS);
  const { pageSize, setPageSize } = usePageSize();
  const { page, offset, goToPage } = usePage(pageSize);
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const search = useRef<HTMLInputElement>(null);
  const [releasing, setReleasing] = useState<SecurityHold | null>(null);

  const filter: SecurityHoldsFilter = { q: q || undefined, limit: pageSize, offset };
  const holds = useQuery({
    queryKey: ["security-holds", filter],
    queryFn: () => api.securityHolds(filter),
    placeholderData: keepRowsOfSameList<SecurityHoldPage>(filter),
  });
  const total = holds.data?.total ?? 0;
  const items = holds.data?.items ?? [];
  const nothingHeld = holds.isSuccess && total === 0 && !q;
  const noMatch = holds.isSuccess && total === 0 && Boolean(q);

  return (
    <PageShell title="Tài khoản bị giữ" wide fill growOnNarrow>
      <p className="mb-3 shrink-0 text-muted-foreground">
        Các tài khoản đang bị khóa vì lý do bảo mật. Trợ lý AI không mở được; chỉ quản trị IT mở sau khi xác minh đúng người.
      </p>
      {!nothingHeld && (
        <div className="mb-3 flex shrink-0 flex-wrap items-center gap-3">
          <label className="flex items-center gap-2">
            Tìm
            <Input ref={search} type="search" className="w-64 max-w-full" placeholder="Mã nhân viên hoặc họ tên" maxLength={SEARCH_MAX_CHARS} value={q} onChange={(event) => changeFilter({ q: event.target.value })} />
          </label>
          <FilterChips chips={q ? [{ id: "q", label: `Tìm: ${q}` }] : []} onRemove={() => changeFilter({ q: "" })} onClear={clearFilters} fallbackFocus={search} hideClearAll={noMatch} />
        </div>
      )}
      {holds.isPending && <TableSkeleton columns={7} />}
      {holds.isError && <ErrorState error={holds.error} onRetry={() => void holds.refetch()} backTo={BACK_TO_QUEUE} />}
      {noMatch && <NoMatchState subject="tài khoản" onClear={clearFilters} />}
      {nothingHeld && <EmptyState title="Không có tài khoản nào đang bị giữ." hint="Khi một tài khoản bị khóa vì lý do bảo mật, nó sẽ hiện ở đây." />}
      {items.length > 0 && <HoldsTable items={items} busy={holds.isPlaceholderData} onRelease={setReleasing} />}
      {holds.isSuccess && (
        <Pager page={page} pageSize={pageSize} total={total} onPageChange={goToPage} onPageSizeChange={setPageSize} loading={holds.isPlaceholderData} />
      )}
      {releasing && (
        <ReleaseHoldDialog
          key={releasing.employee_code}
          account={releasing}
          onClose={() => setReleasing(null)}
          onReleased={() => setReleasing(null)}
        />
      )}
    </PageShell>
  );
}
