import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { AccessHolderList, AccessHoldersFilter } from "@/api/types";
import { ListBody } from "@/components/ListBody";
import { ROW_ENTRY, RowList } from "@/components/Lists";
import { EmptyState } from "@/components/States";
import { Select } from "@/components/ui/input";
import { Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
import { grantSourceLabel } from "@/lib/labels";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { BACK_TO } from "@/lib/routes";
import { LIST_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { useFilterUpdate, useListPaging, useSearchParam } from "@/lib/useSearchParam";

const LABEL = "Người đang có quyền vào tài nguyên của tôi";
export const RESOURCE_PARAM = "resource";

interface HoldersProps {
  items: AccessHolderList["items"];
  busy: boolean;
}

const rowKey = (item: HoldersProps["items"][number]) => `${item.resource_code}-${item.employee_code}`;
const expiry = (value: string | null) => (value ? formatDateTime(value) : "Không");

function HolderRows({ items, busy }: HoldersProps) {
  return (
    <RowList label={LABEL} busy={busy}>
      {items.map((item) => (
        <li key={rowKey(item)} className={ROW_ENTRY}>
          <span className="text-cell font-medium">
            {item.employee_name} ({item.employee_code})
          </span>
          <span>
            {item.resource_name} ({item.resource_code})
          </span>
          <span className="text-xs text-muted-foreground">
            {item.department_name}, {grantSourceLabel(item.granted_via).toLowerCase()}, cấp{" "}
            {formatDateTime(item.granted_at)}
            {item.expires_at && `, hết hạn ${formatDateTime(item.expires_at)}`}
          </span>
        </li>
      ))}
    </RowList>
  );
}

function HolderTable({ items, busy }: HoldersProps) {
  return (
    <Table label={LABEL} busy={busy}>
      <thead>
        <tr>
          <TableHead>Người có quyền</TableHead>
          <TableHead>Phòng ban</TableHead>
          <TableHead>Tài nguyên</TableHead>
          <TableHead>Mã quyền</TableHead>
          <TableHead>Nguồn cấp</TableHead>
          <TableHead numeric>Ngày cấp</TableHead>
          <TableHead numeric>Hết hạn</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((item) => (
          <TableRow key={rowKey(item)}>
            <TableCell className="whitespace-nowrap">
              <span className="flex gap-1">
                <TruncatedText text={item.employee_name} className="max-w-56" />
                <span className="text-muted-foreground tabular-nums">({item.employee_code})</span>
              </span>
            </TableCell>
            <TableCell>
              <TruncatedText text={item.department_name} className="max-w-56" />
            </TableCell>
            <TableCell className="w-full min-w-40 max-w-0">
              <TruncatedText text={item.resource_name} />
            </TableCell>
            <TableCell className="whitespace-nowrap">{item.resource_code}</TableCell>
            <TableCell className="whitespace-nowrap">{grantSourceLabel(item.granted_via)}</TableCell>
            <TableCell numeric className="whitespace-nowrap">
              {formatDateTime(item.granted_at)}
            </TableCell>
            <TableCell numeric className="whitespace-nowrap">
              {expiry(item.expires_at)}
            </TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}

/** FR-ACCESS-06: who holds access to what this person owns. Read only, so no row opens. */
export function AccessHolders() {
  const paging = useListPaging();
  const asList = useMediaQuery(LIST_QUERY);
  const [resource] = useSearchParam(RESOURCE_PARAM);
  const changeFilter = useFilterUpdate();
  const owned = useQuery({ queryKey: queryKeys.ownedResources, queryFn: api.ownedResources });
  const filter: AccessHoldersFilter = {
    resource: resource || undefined,
    limit: paging.pageSize,
    offset: paging.offset,
  };
  const holders = useQuery({
    queryKey: queryKeys.accessHolders(filter),
    queryFn: () => api.accessHolders(filter),
    placeholderData: keepRowsOfSameList<AccessHolderList>(filter),
  });
  return (
    <>
      <div className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 px-(--page-gutter) py-2 text-cell">
        <label className="flex min-w-0 items-center gap-2">
          <span className="whitespace-nowrap">Tài nguyên</span>
          <Select value={resource} onChange={(event) => changeFilter({ [RESOURCE_PARAM]: event.target.value })}>
            <option value="">Tất cả</option>
            {owned.data?.map((item) => (
              <option key={item.resource_code} value={item.resource_code}>
                {item.resource_name} ({item.holder_count} người)
              </option>
            ))}
          </Select>
        </label>
        <p className="text-muted-foreground">
          Danh sách để bạn nắm thông tin. Cần gỡ quyền của ai, hãy báo bộ phận IT.
        </p>
      </div>
      <ListBody
        list={holders}
        columns={7}
        paging={paging}
        filters={{
          active: resource !== "",
          subject: "người nào đang có quyền",
          onClear: () => changeFilter({ [RESOURCE_PARAM]: "" }),
        }}
        backTo={BACK_TO.approvals}
        empty={<EmptyState title="Chưa có ai được cấp quyền vào tài nguyên của bạn." />}
      >
        {(items, busy) =>
          asList ? <HolderRows items={items} busy={busy} /> : <HolderTable items={items} busy={busy} />
        }
      </ListBody>
    </>
  );
}
