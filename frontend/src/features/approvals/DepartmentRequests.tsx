import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { DepartmentRequestList, PageFilter } from "@/api/types";
import { ListBody } from "@/components/ListBody";
import { ROW_ENTRY, RowList } from "@/components/Lists";
import { EmptyState } from "@/components/States";
import { ApprovalStatusBadge } from "@/components/TicketBadges";
import { Table, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { BACK_TO } from "@/lib/routes";
import { LIST_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { useListPaging } from "@/lib/useSearchParam";

const LABEL = "Yêu cầu quyền của nhân viên phòng tôi";

interface RequestsProps {
  items: DepartmentRequestList["items"];
  busy: boolean;
}

function RequestRows({ items, busy }: RequestsProps) {
  return (
    <RowList label={LABEL} busy={busy}>
      {items.map((item) => (
        <li key={item.approval_number} className={ROW_ENTRY}>
          <span className="flex flex-wrap items-center gap-x-3 text-cell">
            <span className="font-medium tabular-nums">{item.approval_number}</span>
            <ApprovalStatusBadge status={item.status} />
          </span>
          <span>{item.resource_name}</span>
          <span className="text-xs text-muted-foreground">
            {item.requester_name} ({item.requester_code}), {item.approver_name} duyệt, gửi{" "}
            {formatDateTime(item.created_at)}
          </span>
        </li>
      ))}
    </RowList>
  );
}

function RequestTable({ items, busy }: RequestsProps) {
  return (
    <Table label={LABEL} busy={busy}>
      <thead>
        <tr>
          <TableHead>Mã</TableHead>
          <TableHead>Người yêu cầu</TableHead>
          <TableHead>Tài nguyên</TableHead>
          <TableHead>Người duyệt</TableHead>
          <TableHead>Trạng thái</TableHead>
          <TableHead numeric>Gửi lúc</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((item) => (
          <TableRow key={item.approval_number}>
            <TableCell className="whitespace-nowrap tabular-nums">{item.approval_number}</TableCell>
            <TableCell>
              {item.requester_name} <span className="text-muted-foreground tabular-nums">({item.requester_code})</span>
            </TableCell>
            <TableCell>{item.resource_name}</TableCell>
            <TableCell>{item.approver_name}</TableCell>
            <TableCell>
              <ApprovalStatusBadge status={item.status} />
            </TableCell>
            <TableCell numeric className="whitespace-nowrap">
              {formatDateTime(item.created_at)}
            </TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}

/** SV-04: what people of the department ask of other resource owners. The head only reads it, so no row opens. */
export function DepartmentRequests() {
  const paging = useListPaging();
  const asList = useMediaQuery(LIST_QUERY);
  const filter: PageFilter = { limit: paging.pageSize, offset: paging.offset };
  const requests = useQuery({
    queryKey: queryKeys.departmentRequests(filter),
    queryFn: () => api.departmentRequests(filter),
    placeholderData: keepRowsOfSameList<DepartmentRequestList>(filter),
    refetchInterval: 30_000,
  });
  return (
    <>
      <p className="shrink-0 px-(--page-gutter) py-2 text-cell text-muted-foreground">
        Nhân viên phòng bạn xin quyền do người khác duyệt. Danh sách này để bạn nắm thông tin, không cần xử lý.
      </p>
      <ListBody
        list={requests}
        columns={6}
        paging={paging}
        backTo={BACK_TO.approvals}
        empty={
          <EmptyState
            title="Chưa có yêu cầu nào."
            hint="Khi nhân viên phòng bạn xin quyền do người khác duyệt, yêu cầu sẽ hiện ở đây."
          />
        }
      >
        {(items, busy) =>
          asList ? <RequestRows items={items} busy={busy} /> : <RequestTable items={items} busy={busy} />
        }
      </ListBody>
    </>
  );
}
