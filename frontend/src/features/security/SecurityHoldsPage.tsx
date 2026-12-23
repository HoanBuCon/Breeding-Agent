import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { SecurityHold, SecurityHoldPage, SecurityHoldsFilter } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { ListBody, emptinessOf } from "@/components/ListBody";
import { PageHeader, PageShell } from "@/components/PageShell";
import { PersonSearch } from "@/components/PersonSearch";
import { EmptyState } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Table, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { BACK_TO } from "@/lib/routes";
import { useClearFilters, useFilterUpdate, useListPaging, useSearchParamValues } from "@/lib/useSearchParam";
import { ReleaseHoldDialog } from "./ReleaseHoldDialog";

const FILTER_PARAMS = ["q"] as const;
const WIDE_ONLY = "max-md:hidden";

function HoldsTable({
  items,
  busy,
  onRelease,
}: {
  items: SecurityHold[];
  busy: boolean;
  onRelease: (account: SecurityHold) => void;
}) {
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
              <Button
                variant="ghost"
                size="row"
                aria-label={`Mở khóa tài khoản ${account.employee_code}`}
                onClick={() => onRelease(account)}
              >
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
  const paging = useListPaging();
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const search = useRef<HTMLInputElement>(null);
  const [releasing, setReleasing] = useState<SecurityHold | null>(null);

  const filter: SecurityHoldsFilter = { q: q || undefined, limit: paging.pageSize, offset: paging.offset };
  const holds = useQuery({
    queryKey: queryKeys.securityHoldList(filter),
    queryFn: () => api.securityHolds(filter),
    placeholderData: keepRowsOfSameList<SecurityHoldPage>(filter),
  });
  const filtered = Boolean(q);
  const { nothingYet, noMatch } = emptinessOf(holds, filtered);

  return (
    <PageShell fill growOnNarrow>
      <PageHeader
        title="Tài khoản bị giữ"
        description="Các tài khoản đang bị khóa vì lý do bảo mật. Trợ lý AI không mở được; chỉ quản trị IT mở sau khi xác minh đúng người."
      >
        {!nothingYet && <PersonSearch inputRef={search} value={q} onChange={(value) => changeFilter({ q: value })} />}
      </PageHeader>
      {!nothingYet && (
        <FilterChips
          chips={q ? [{ id: "q", label: `Tìm: ${q}` }] : []}
          onRemove={() => changeFilter({ q: "" })}
          onClear={clearFilters}
          fallbackFocus={search}
          hideClearAll={noMatch}
          className="px-(--page-gutter) pb-2"
        />
      )}
      <ListBody
        list={holds}
        columns={7}
        paging={paging}
        filters={{ active: filtered, subject: "tài khoản", onClear: clearFilters }}
        backTo={BACK_TO.desk}
        empty={
          <EmptyState
            title="Không có tài khoản nào đang bị giữ."
            hint="Khi một tài khoản bị khóa vì lý do bảo mật, nó sẽ hiện ở đây."
          />
        }
      >
        {(items, busy) => <HoldsTable items={items} busy={busy} onRelease={setReleasing} />}
      </ListBody>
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
