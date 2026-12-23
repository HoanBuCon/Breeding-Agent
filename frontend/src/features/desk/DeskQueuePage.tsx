import { useQuery } from "@tanstack/react-query";
import { useRef, type RefObject } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type {
  AssignedGroup,
  DeskFilter,
  DeskSortKey,
  DeskTicketPage,
  DeskTicketSummary,
  Priority,
  TicketStatus,
} from "@/api/types";
import { FilterChips, type FilterChip } from "@/components/FilterChips";
import { FilterPanel } from "@/components/FilterPanel";
import { ListBody, emptinessOf } from "@/components/ListBody";
import { RowLinkEntry, RowList } from "@/components/Lists";
import { PageHeader, PageShell } from "@/components/PageShell";
import { EmptyState } from "@/components/States";
import { PriorityBadge, SlaText, StatusBadge } from "@/components/TicketBadges";
import { Checkbox, Select } from "@/components/ui/input";
import {
  RowLink,
  SortableTableHead,
  Table,
  TableCell,
  TableHead,
  TableRow,
  TruncatedText,
} from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
import {
  categoryLabel,
  categoryText,
  GROUP_LABEL,
  groupLabel,
  PRIORITIES,
  priorityLabel,
  STATUSES,
  statusLabel,
  subcategoryLabel,
} from "@/lib/labels";
import { Tooltip } from "@/components/ui/tooltip";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { BACK_TO, deskTicketPath } from "@/lib/routes";
import { cleanSearchText } from "@/lib/search";
import { useSort, type SortState } from "@/lib/sort";
import { LIST_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { useNow } from "@/lib/useNow";
import { useClearFilters, useFilterUpdate, useListPaging, useSearchParam } from "@/lib/useSearchParam";
import { EXTERNAL_DESK_NOTICE, useExternalDesk } from "./externalDesk";

const FILTER_PARAMS = ["status", "priority", "group", "q", "mine"] as const;
type FilterName = (typeof FILTER_PARAMS)[number];
const GROUPS = Object.keys(GROUP_LABEL) as AssignedGroup[];
const SORT_KEYS = [
  "number",
  "subject",
  "status",
  "priority",
  "sla_resolve_due",
  "updated_at",
] as const satisfies readonly DeskSortKey[];
const MINE_ON = "1";
const REFRESH_MS = 20_000;
const NO_REQUESTER = "Chưa xác định";
const NO_ASSIGNEE = "Chưa nhận";
// Dense cells and capped people columns keep all nine columns inside a 1366 px screen (UI_DESIGN 5.1).
const DENSE_CELLS = "[&_td]:px-2 [&_th]:px-2";
const PERSON_CELL = "max-w-26 2xl:max-w-44";

const rowTooltip = (ticket: DeskTicketSummary) =>
  `${ticket.subject}. Người yêu cầu: ${ticket.requester_name ?? NO_REQUESTER}. Người xử lý: ${ticket.assignee_name ?? NO_ASSIGNEE}.`;

interface Filters {
  status: string;
  priority: string;
  group: string;
  q: string;
  mine: boolean;
}

function chipsOf({ status, priority, group, q, mine }: Filters): FilterChip[] {
  const chips: FilterChip[] = [];
  if (status) chips.push({ id: "status", label: `Trạng thái: ${statusLabel(status)}` });
  if (priority)
    chips.push({ id: "priority", label: `Ưu tiên: ${priority} (${priorityLabel(priority).toLowerCase()})` });
  if (group) chips.push({ id: "group", label: `Nhóm: ${groupLabel(group)}` });
  if (q) chips.push({ id: "q", label: `Từ khóa: ${q}` });
  if (mine) chips.push({ id: "mine", label: "Của tôi" });
  return chips;
}

interface FilterBarProps extends Omit<Filters, "q"> {
  firstControl: RefObject<HTMLSelectElement | null>;
  onChange: (name: FilterName, value: string) => void;
}

function FilterBar({ status, priority, group, mine, firstControl, onChange }: FilterBarProps) {
  return (
    <>
      <label className="flex items-center gap-2">
        Trạng thái
        <Select ref={firstControl} value={status} onChange={(e) => onChange("status", e.target.value)}>
          <option value="">Tất cả</option>
          {STATUSES.map((value) => (
            <option key={value} value={value}>
              {statusLabel(value)}
            </option>
          ))}
        </Select>
      </label>
      <label className="flex items-center gap-2">
        Ưu tiên
        <Select value={priority} onChange={(e) => onChange("priority", e.target.value)}>
          <option value="">Tất cả</option>
          {PRIORITIES.map((value) => (
            <option key={value}>{value}</option>
          ))}
        </Select>
      </label>
      <label className="flex items-center gap-2">
        Nhóm
        <Select value={group} onChange={(e) => onChange("group", e.target.value)}>
          <option value="">Tất cả</option>
          {GROUPS.map((value) => (
            <option key={value} value={value}>
              {GROUP_LABEL[value]}
            </option>
          ))}
        </Select>
      </label>
      <label className="flex min-h-(--control-height) items-center gap-2 pointer-coarse:min-h-11">
        <Checkbox checked={mine} onChange={(e) => onChange("mine", e.target.checked ? MINE_ON : "")} />
        Của tôi
      </label>
    </>
  );
}

export function DeskQueuePage() {
  const [status] = useSearchParam("status");
  const [priority] = useSearchParam("priority");
  const [group] = useSearchParam("group");
  const [qParam] = useSearchParam("q");
  const [mineParam] = useSearchParam("mine");
  const asList = useMediaQuery(LIST_QUERY);
  const q = cleanSearchText(qParam);
  const mine = mineParam === MINE_ON;
  const paging = useListPaging();
  const { sort, toggle } = useSort(SORT_KEYS);
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const firstControl = useRef<HTMLSelectElement>(null);
  const now = useNow();
  const readOnly = useExternalDesk();

  const filter: DeskFilter = {
    q: q || undefined,
    mine: mine || undefined,
    status: status ? [status as TicketStatus] : undefined,
    priority: (priority || undefined) as Priority | undefined,
    group: (group || undefined) as AssignedGroup | undefined,
    sort: sort?.key,
    order: sort?.order,
    limit: paging.pageSize,
    offset: paging.offset,
  };
  const queue = useQuery({
    queryKey: queryKeys.deskQueue(filter),
    queryFn: () => api.deskQueue(filter),
    placeholderData: keepRowsOfSameList<DeskTicketPage>(filter),
    refetchInterval: REFRESH_MS,
  });
  const filters: Filters = { status, priority, group, q, mine };
  const chips = chipsOf(filters);
  const filtered = chips.length > 0;
  const { nothingYet, noMatch } = emptinessOf(queue, filtered);

  return (
    <PageShell fill growOnNarrow>
      <PageHeader title="Hàng đợi" description={readOnly ? EXTERNAL_DESK_NOTICE : undefined}>
        {!nothingYet && (
          <FilterPanel active={chips.length}>
            <FilterBar
              status={status}
              priority={priority}
              group={group}
              mine={mine}
              firstControl={firstControl}
              onChange={(name, value) => changeFilter({ [name]: value })}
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
        list={queue}
        columns={SORT_KEYS.length + 3}
        paging={paging}
        filters={{ active: filtered, subject: "ticket", onClear: clearFilters }}
        backTo={BACK_TO.desk}
        empty={<EmptyState title="Hàng đợi trống." hint="Chưa có ticket nào cần xử lý." />}
      >
        {(items, busy) =>
          asList ? (
            <QueueRows items={items} busy={busy} now={now} />
          ) : (
            <QueueTable items={items} busy={busy} sort={sort} onSort={toggle} now={now} />
          )
        }
      </ListBody>
    </PageShell>
  );
}

/** Two lines a ticket: what state it is in and how much time is left, then its title. */
function QueueRows({ items, busy, now }: { items: readonly DeskTicketSummary[]; busy: boolean; now: Date }) {
  return (
    <RowList label="Danh sách ticket trong hàng đợi" busy={busy}>
      {items.map((ticket) => (
        <RowLinkEntry key={ticket.number} to={deskTicketPath(ticket.number)}>
          <span className="flex flex-wrap items-center gap-x-3 text-cell">
            <span className="font-medium tabular-nums">{ticket.number}</span>
            <PriorityBadge priority={ticket.priority} />
            <StatusBadge status={ticket.status} />
            <span className="ml-auto tabular-nums">
              <SlaText
                status={ticket.status}
                due={ticket.sla_resolve_due}
                createdAt={ticket.created_at}
                breached={ticket.sla_breached}
                now={now}
              />
            </span>
          </span>
          <span className="line-clamp-2">{ticket.subject}</span>
        </RowLinkEntry>
      ))}
    </RowList>
  );
}

interface QueueTableProps {
  items: readonly DeskTicketSummary[];
  busy: boolean;
  sort: SortState<DeskSortKey> | null;
  onSort: (key: DeskSortKey) => void;
  now: Date;
}

function QueueTable({ items, busy, sort, onSort, now }: QueueTableProps) {
  const head = (key: DeskSortKey, title: string, numeric?: boolean) => (
    <SortableTableHead direction={sort?.key === key ? sort.order : null} onSort={() => onSort(key)} numeric={numeric}>
      {title}
    </SortableTableHead>
  );
  return (
    <Table label="Danh sách ticket trong hàng đợi" busy={busy} className={DENSE_CELLS}>
      <thead>
        <tr>
          {head("number", "Mã")}
          {head("subject", "Tiêu đề")}
          {head("status", "Trạng thái")}
          {head("priority", "Ưu tiên")}
          <TableHead>Danh mục</TableHead>
          <TableHead>Người yêu cầu</TableHead>
          <TableHead>Người xử lý</TableHead>
          {head("sla_resolve_due", "SLA còn lại", true)}
          {head("updated_at", "Cập nhật", true)}
        </tr>
      </thead>
      <tbody>
        {items.map((ticket) => (
          <TableRow key={ticket.number}>
            <TableCell className="whitespace-nowrap tabular-nums">
              <RowLink to={deskTicketPath(ticket.number)} fullText={rowTooltip(ticket)}>
                {ticket.number}
              </RowLink>
            </TableCell>
            <TableCell className="w-full min-w-32 max-w-0">
              <TruncatedText text={ticket.subject} />
            </TableCell>
            <TableCell>
              <StatusBadge status={ticket.status} />
            </TableCell>
            <TableCell>
              <PriorityBadge priority={ticket.priority} />
            </TableCell>
            <TableCell className="whitespace-nowrap">
              <Tooltip content={categoryText(ticket.category, ticket.subcategory)}>
                <span className="block max-w-28 2xl:max-w-44 truncate">
                  <span className="sr-only">{categoryLabel(ticket.category)} /</span>{" "}
                  {subcategoryLabel(ticket.subcategory)}
                </span>
              </Tooltip>
            </TableCell>
            <TableCell>
              <TruncatedText text={ticket.requester_name ?? NO_REQUESTER} className={PERSON_CELL} />
            </TableCell>
            <TableCell>
              <TruncatedText text={ticket.assignee_name ?? NO_ASSIGNEE} className={PERSON_CELL} />
            </TableCell>
            <TableCell numeric className="whitespace-nowrap">
              <SlaText
                status={ticket.status}
                due={ticket.sla_resolve_due}
                createdAt={ticket.created_at}
                breached={ticket.sla_breached}
                now={now}
              />
            </TableCell>
            <TableCell numeric className="whitespace-nowrap">
              {formatDateTime(ticket.updated_at)}
            </TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}
