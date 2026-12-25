import { MoreHorizontal } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { PeopleFilter, PeoplePage as PeopleList, Person, PersonActionName } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { ListBody, emptinessOf } from "@/components/ListBody";
import { ROW_ENTRY, RowList } from "@/components/Lists";
import { PageHeader, PageShell } from "@/components/PageShell";
import { EmploymentBadge } from "@/components/PersonBadges";
import { PersonSearch } from "@/components/PersonSearch";
import { EmptyState } from "@/components/States";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tooltip } from "@/components/ui/tooltip";
import { Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { LIST_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { useClearFilters, useFilterUpdate, useListPaging, useSearchParamValues } from "@/lib/useSearchParam";
import { ACTION_LABEL, PersonActionDialog } from "./PersonActionDialog";

const FILTER_PARAMS = ["q"] as const;

type Chosen = { action: PersonActionName; person: Person };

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
            <EmploymentBadge status={person.employment_status} />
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
            <TableCell>
              <TruncatedText text={person.full_name} className="max-w-56" />
            </TableCell>
            <TableCell>
              <TruncatedText text={person.department_name} className="max-w-56" />
            </TableCell>
            <TableCell className="w-full min-w-32 max-w-0">
              <TruncatedText text={person.title} />
            </TableCell>
            <TableCell className="whitespace-nowrap">
              <EmploymentBadge status={person.employment_status} />
            </TableCell>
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
  const paging = useListPaging();
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const search = useRef<HTMLInputElement>(null);
  const asList = useMediaQuery(LIST_QUERY);
  const [chosen, setChosen] = useState<Chosen | null>(null);

  const filter: PeopleFilter = { q: q || undefined, limit: paging.pageSize, offset: paging.offset };
  const people = useQuery({
    queryKey: queryKeys.peopleList(filter),
    queryFn: () => api.people(filter),
    placeholderData: keepRowsOfSameList<PeopleList>(filter),
  });
  const filtered = Boolean(q);
  const { nothingYet, noMatch } = emptinessOf(people, filtered);

  return (
    <PageShell fill growOnNarrow>
      <PageHeader
        title="Nhân sự"
        description="Tiếp nhận, chuyển phòng và cho nghỉ việc. Nhân viên IT và tài khoản đặc quyền do quản trị IT xử lý nên không có ở đây."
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
        list={people}
        columns={6}
        paging={paging}
        filters={{ active: filtered, subject: "nhân viên", onClear: clearFilters }}
        empty={<EmptyState title="Không có nhân viên nào bạn thao tác được." />}
      >
        {(items, busy) =>
          asList ? (
            <PeopleRows items={items} busy={busy} onChoose={setChosen} />
          ) : (
            <PeopleTable items={items} busy={busy} onChoose={setChosen} />
          )
        }
      </ListBody>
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
