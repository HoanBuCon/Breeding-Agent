import { CircleCheck, CircleMinus, Clock, MoreHorizontal, type LucideIcon } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api, type PeopleFilter } from "@/api/endpoints";
import type { EmploymentStatus, PeoplePage as PeopleList, Person, PersonActionName } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { Pager } from "@/components/Pager";
import { ROW_ENTRY, RowList } from "@/components/Lists";
import { PageHeader, PageShell } from "@/components/Shared";
import { EmptyState, ErrorState, NoMatchState, TableSkeleton } from "@/components/States";
import { StatusMark } from "@/components/TicketBadges";
import type { BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Tooltip } from "@/components/ui/tooltip";
import { Input } from "@/components/ui/input";
import { Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { NARROW_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { useClearFilters, useFilterUpdate, usePage, usePageSize, useSearchParamValues } from "@/lib/useSearchParam";
import { ACTION_LABEL, PersonActionDialog } from "./PersonActionDialog";

const FILTER_PARAMS = ["q"] as const;
/** The server's cap for the search text (MAX_SEARCH_CHARS in api/routers/people.py). */
const SEARCH_MAX_CHARS = 100;
const EMPLOYMENT: Record<EmploymentStatus, { label: string; tone: BadgeTone; icon: LucideIcon }> = {
  pre_hire: { label: "Chưa vào làm", tone: "info", icon: Clock },
  active: { label: "Đang làm việc", tone: "success", icon: CircleCheck },
  terminated: { label: "Đã nghỉ việc", tone: "neutral", icon: CircleMinus },
};

type Chosen = { action: PersonActionName; person: Person };

function EmploymentBadge({ person }: { person: Person }) {
  const { label, ...appearance } = EMPLOYMENT[person.employment_status];
  return <StatusMark appearance={appearance}>{label}</StatusMark>;
}

const DESTRUCTIVE: readonly PersonActionName[] = ["offboard"];
/** More text actions than this do not sit well in one row; they move into a menu. */
const ROW_ACTION_LIMIT = 2;

/** The actions of one person, on one line so a row keeps the height of the others. */
export function PersonActions({ person, onChoose }: { person: Person; onChoose: (chosen: Chosen) => void }) {
  if (person.actions.length > ROW_ACTION_LIMIT) {
    const label = `Thao tác cho ${person.employee_code}`;
    return (
      <DropdownMenu>
        <Tooltip content={label}>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="row" aria-label={label}>
              <MoreHorizontal className="size-4" aria-hidden />
            </Button>
          </DropdownMenuTrigger>
        </Tooltip>
        <DropdownMenuContent>
          {person.actions.map((action) => (
            <DropdownMenuItem key={action} onSelect={() => onChoose({ action, person })}>
              {ACTION_LABEL[action]}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
    );
  }
  return (
    <div className="flex gap-4">
      {person.actions.map((action) => (
        <Button
          key={action}
          variant={DESTRUCTIVE.includes(action) ? "destructive" : "ghost"}
          size="row"
          aria-label={`${ACTION_LABEL[action]} ${person.employee_code}`}
          onClick={() => onChoose({ action, person })}
        >
          {ACTION_LABEL[action]}
        </Button>
      ))}
    </div>
  );
}

interface PeopleListProps {
  items: Person[];
  busy: boolean;
  onChoose: (chosen: Chosen) => void;
}

function PeopleRows({ items, busy, onChoose }: PeopleListProps) {
  return (
    <RowList label="Danh sách nhân viên" busy={busy}>
      {items.map((person) => (
        <li key={person.employee_code} className={ROW_ENTRY}>
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{person.full_name}</span>
            <EmploymentBadge person={person} />
          </span>
          <span className="text-xs text-muted-foreground">
            {person.employee_code}, {person.department_name}, {person.title}
          </span>
          <PersonActions person={person} onChoose={onChoose} />
        </li>
      ))}
    </RowList>
  );
}

function PeopleTable({ items, busy, onChoose }: PeopleListProps) {
  return (
    <Table label="Danh sách nhân viên" busy={busy}>
      <thead>
        <tr>
          <TableHead>Mã</TableHead>
          <TableHead>Họ tên</TableHead>
          <TableHead>Phòng ban</TableHead>
          <TableHead>Chức danh</TableHead>
          <TableHead>Trạng thái</TableHead>
          <TableHead>Thao tác</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((person) => (
          <TableRow key={person.employee_code}>
            <TableCell className="whitespace-nowrap tabular-nums">{person.employee_code}</TableCell>
            <TableCell className="whitespace-nowrap">{person.full_name}</TableCell>
            <TableCell className="whitespace-nowrap">{person.department_name}</TableCell>
            <TableCell className="w-full min-w-32 max-w-0">
              <TruncatedText text={person.title} />
            </TableCell>
            <TableCell className="whitespace-nowrap"><EmploymentBadge person={person} /></TableCell>
            <TableCell className="whitespace-nowrap">
              <PersonActions person={person} onChoose={onChoose} />
            </TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}

export function PeoplePage() {
  const { q } = useSearchParamValues(FILTER_PARAMS);
  const { pageSize, setPageSize } = usePageSize();
  const { page, offset, goToPage } = usePage(pageSize);
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const search = useRef<HTMLInputElement>(null);
  const narrow = useMediaQuery(NARROW_QUERY);
  const [chosen, setChosen] = useState<Chosen | null>(null);

  const filter: PeopleFilter = { q: q || undefined, limit: pageSize, offset };
  const people = useQuery({
    queryKey: ["people", "list", filter],
    queryFn: () => api.people(filter),
    placeholderData: keepRowsOfSameList<PeopleList>(filter),
  });
  const total = people.data?.total ?? 0;
  const items = people.data?.items ?? [];
  const nobody = people.isSuccess && total === 0 && !q;
  const noMatch = people.isSuccess && total === 0 && Boolean(q);

  return (
    <PageShell fill growOnNarrow>
      <PageHeader title="Nhân sự" description="Tiếp nhận, chuyển phòng và cho nghỉ việc. Nhân viên IT và tài khoản đặc quyền do quản trị IT xử lý nên không có ở đây.">
        {!nobody && (
          <label className="flex items-center gap-2 text-cell">
            Tìm
            <Input ref={search} type="search" className="w-64 max-w-full" placeholder="Mã nhân viên hoặc họ tên" maxLength={SEARCH_MAX_CHARS} value={q} onChange={(event) => changeFilter({ q: event.target.value })} />
          </label>
        )}
      </PageHeader>
      {!nobody && (
        <FilterChips chips={q ? [{ id: "q", label: `Tìm: ${q}` }] : []} onRemove={() => changeFilter({ q: "" })} onClear={clearFilters} fallbackFocus={search} hideClearAll={noMatch} className="px-(--page-gutter) pb-2" />
      )}
      {people.isPending && <TableSkeleton columns={6} />}
      {people.isError && <ErrorState error={people.error} onRetry={() => void people.refetch()} />}
      {noMatch && <NoMatchState subject="nhân viên" onClear={clearFilters} />}
      {nobody && <EmptyState title="Không có nhân viên nào bạn thao tác được." />}
      {items.length > 0 &&
        (narrow ? (
          <PeopleRows items={items} busy={people.isPlaceholderData} onChoose={setChosen} />
        ) : (
          <PeopleTable items={items} busy={people.isPlaceholderData} onChoose={setChosen} />
        ))}
      {people.isSuccess && (
        <Pager page={page} pageSize={pageSize} total={total} onPageChange={goToPage} onPageSizeChange={setPageSize} loading={people.isPlaceholderData} className="mt-auto" />
      )}
      {chosen && (
        <PersonActionDialog
          key={`${chosen.action}-${chosen.person.employee_code}`}
          action={chosen.action}
          person={chosen.person}
          onClose={() => setChosen(null)}
        />
      )}
    </PageShell>
  );
}
