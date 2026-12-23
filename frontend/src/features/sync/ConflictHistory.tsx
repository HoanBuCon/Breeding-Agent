import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { PageFilter, SyncConflict, SyncConflictPage } from "@/api/types";
import { ListBody } from "@/components/ListBody";
import { EmptyState } from "@/components/States";
import { RowLink, Table, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { BACK_TO, deskTicketPath } from "@/lib/routes";
import { useListPaging } from "@/lib/useSearchParam";
import { CONFLICT_KIND_LABEL, conflictValue } from "./conflictLabels";

const REFRESH_MS = 30_000;
const WIDE_ONLY = "max-md:hidden";

function ConflictTable({ items, busy }: { items: SyncConflict[]; busy: boolean }) {
  return (
    <Table label="Lịch sử xung đột" busy={busy}>
      <thead>
        <tr>
          <TableHead>Thời điểm</TableHead>
          <TableHead>Số ticket</TableHead>
          <TableHead>Loại</TableHead>
          <TableHead className={WIDE_ONLY}>Ở đây</TableHead>
          <TableHead className={WIDE_ONLY}>Bên ngoài</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((conflict, index) => {
          const here = conflictValue(conflict.core_value, "core");
          const there = conflictValue(conflict.external_value, "external");
          return (
            <TableRow key={`${conflict.ticket_number}-${conflict.created_at}-${index}`}>
              <TableCell className="tabular-nums md:whitespace-nowrap">
                <time dateTime={conflict.created_at}>{formatDateTime(conflict.created_at)}</time>
              </TableCell>
              <TableCell className="whitespace-nowrap tabular-nums">
                <RowLink to={deskTicketPath(conflict.ticket_number)} fullText={conflict.subject}>
                  {conflict.ticket_number}
                </RowLink>
              </TableCell>
              <TableCell className="w-full py-1">
                {CONFLICT_KIND_LABEL[conflict.kind]}
                <span className="block text-xs text-muted-foreground md:hidden">
                  Ở đây: {here}. Bên ngoài: {there}.
                </span>
              </TableCell>
              <TableCell className={`${WIDE_ONLY} whitespace-nowrap`}>{here}</TableCell>
              <TableCell className={`${WIDE_ONLY} whitespace-nowrap`}>{there}</TableCell>
            </TableRow>
          );
        })}
      </tbody>
    </Table>
  );
}

/** What the sync overrode or left alone, newest first. A record of the past: nothing to act on here. */
export function ConflictHistory() {
  const paging = useListPaging();
  const filter: PageFilter = { limit: paging.pageSize, offset: paging.offset };
  const conflicts = useQuery({
    queryKey: queryKeys.syncConflicts(filter),
    queryFn: () => api.syncConflicts(filter),
    placeholderData: keepRowsOfSameList<SyncConflictPage>(filter),
    refetchInterval: REFRESH_MS,
  });
  return (
    <ListBody
      list={conflicts}
      columns={5}
      paging={paging}
      backTo={BACK_TO.desk}
      empty={<EmptyState title="Chưa có xung đột nào được ghi lại." />}
    >
      {(items, busy) => <ConflictTable items={items} busy={busy} />}
    </ListBody>
  );
}
