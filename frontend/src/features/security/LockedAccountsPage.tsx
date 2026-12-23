import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { LockedAccount, LockedAccountPage, LockedAccountsFilter } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { ListBody, emptinessOf } from "@/components/ListBody";
import { PageHeader, PageShell } from "@/components/PageShell";
import { PersonSearch } from "@/components/PersonSearch";
import { EmptyState } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Table, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { BACK_TO } from "@/lib/routes";
import { useClearFilters, useFilterUpdate, useListPaging, useSearchParamValues } from "@/lib/useSearchParam";
import { UnlockDialog } from "./UnlockDialog";

const FILTER_PARAMS = ["q"] as const;
const WIDE_ONLY = "max-md:hidden";

/** Why the account is locked; a lock after wrong passwords also says when it ends by itself. */
function lockText(account: LockedAccount): string {
  if (account.lock_reason === "security_hold") return "Bảo mật";
  return account.locked_until ? `Sai mật khẩu, tự mở lúc ${formatDateTime(account.locked_until)}` : "Sai mật khẩu";
}

function AccountsTable({
  items,
  busy,
  onUnlock,
}: {
  items: LockedAccount[];
  busy: boolean;
  onUnlock: (account: LockedAccount) => void;
}) {
  return (
    <Table label="Tài khoản đang bị khóa" busy={busy}>
      <thead>
        <tr>
          <TableHead>Mã nhân viên</TableHead>
          <TableHead>Họ tên</TableHead>
          <TableHead className={WIDE_ONLY}>Lý do khóa</TableHead>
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
                <span className="block">{lockText(account)}</span>
              </span>
            </TableCell>
            <TableCell className={WIDE_ONLY}>{lockText(account)}</TableCell>
            <TableCell className={WIDE_ONLY}>{account.department_name}</TableCell>
            <TableCell className={WIDE_ONLY}>{account.title}</TableCell>
            <TableCell className={WIDE_ONLY}>{account.username}</TableCell>
            <TableCell className={WIDE_ONLY}>{account.is_privileged ? "Có" : "Không"}</TableCell>
            <TableCell>
              <Button
                variant="ghost"
                size="row"
                aria-label={`Mở khóa tài khoản ${account.employee_code}`}
                onClick={() => onUnlock(account)}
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

export function LockedAccountsPage() {
  const { q } = useSearchParamValues(FILTER_PARAMS);
  const paging = useListPaging();
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const search = useRef<HTMLInputElement>(null);
  const [unlocking, setUnlocking] = useState<LockedAccount | null>(null);

  const filter: LockedAccountsFilter = { q: q || undefined, limit: paging.pageSize, offset: paging.offset };
  const accounts = useQuery({
    queryKey: queryKeys.lockedAccountList(filter),
    queryFn: () => api.lockedAccounts(filter),
    placeholderData: keepRowsOfSameList<LockedAccountPage>(filter),
  });
  const filtered = Boolean(q);
  const { nothingYet, noMatch } = emptinessOf(accounts, filtered);

  return (
    <PageShell fill growOnNarrow>
      <PageHeader
        title="Tài khoản bị khóa"
        description="Khóa vì bảo mật chỉ quản trị IT mở được. Khóa do nhập sai mật khẩu tự mở sau 15 phút, có thể mở sớm tại đây."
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
        list={accounts}
        columns={8}
        paging={paging}
        filters={{ active: filtered, subject: "tài khoản", onClear: clearFilters }}
        backTo={BACK_TO.desk}
        empty={
          <EmptyState
            title="Không có tài khoản nào đang bị khóa."
            hint="Tài khoản bị khóa vì bảo mật hoặc do nhập sai mật khẩu sẽ hiện ở đây."
          />
        }
      >
        {(items, busy) => <AccountsTable items={items} busy={busy} onUnlock={setUnlocking} />}
      </ListBody>
      {unlocking && (
        <UnlockDialog
          key={unlocking.employee_code}
          account={unlocking}
          onClose={() => setUnlocking(null)}
          onUnlocked={() => setUnlocking(null)}
        />
      )}
    </PageShell>
  );
}
