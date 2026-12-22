import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api, type PeopleFilter } from "@/api/endpoints";
import type { EmploymentStatus, PeoplePage as PeopleList, Person, PersonActionName } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { Pager } from "@/components/Pager";
import { PageShell } from "@/components/Shared";
import { EmptyState, ErrorState, NoMatchState, TableSkeleton } from "@/components/States";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { useClearFilters, useFilterUpdate, usePage, usePageSize, useSearchParamValues } from "@/lib/useSearchParam";
import { ACTION_LABEL, PersonActionDialog } from "./PersonActionDialog";

const FILTER_PARAMS = ["q"] as const;
/** The server's cap for the search text (MAX_SEARCH_CHARS in api/routers/people.py). */
const SEARCH_MAX_CHARS = 100;
const WIDE_ONLY = "max-md:hidden";
const EMPLOYMENT: Record<EmploymentStatus, { label: string; tone: BadgeTone }> = {
  pre_hire: { label: "Chưa vào làm", tone: "info" },
  active: { label: "Đang làm việc", tone: "success" },
  terminated: { label: "Đã nghỉ việc", tone: "neutral" },
};

type Chosen = { action: PersonActionName; person: Person };

function PeopleTable({ items, busy, onChoose }: { items: Person[]; busy: boolean; onChoose: (chosen: Chosen) => void }) {
  return (
    <Table label="Danh sách nhân viên" busy={busy}>
      <thead>
        <tr>
          <TableHead className={WIDE_ONLY}>Mã</TableHead>
          <TableHead>Họ tên</TableHead>
          <TableHead className={WIDE_ONLY}>Phòng ban</TableHead>
          <TableHead className={WIDE_ONLY}>Chức danh</TableHead>
          <TableHead className={WIDE_ONLY}>Trạng thái</TableHead>
          <TableHead>Thao tác</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((person) => (
          <TableRow key={person.employee_code}>
            <TableCell className={`${WIDE_ONLY} tabular-nums`}>{person.employee_code}</TableCell>
            <TableCell>
              {person.full_name}
              <span className="block text-xs text-muted-foreground md:hidden">
                {person.employee_code}, {person.department_name}, {EMPLOYMENT[person.employment_status].label.toLowerCase()}
              </span>
            </TableCell>
            <TableCell className={WIDE_ONLY}>{person.department_name}</TableCell>
            <TableCell className={WIDE_ONLY}>{person.title}</TableCell>
            <TableCell className={WIDE_ONLY}>
              <Badge tone={EMPLOYMENT[person.employment_status].tone}>{EMPLOYMENT[person.employment_status].label}</Badge>
            </TableCell>
            <TableCell>
              <div className="flex flex-wrap gap-2">
                {person.actions.map((action) => (
                  <Button
                    key={action}
                    variant="outline"
                    size="sm"
                    aria-label={`${ACTION_LABEL[action]} ${person.employee_code}`}
                    onClick={() => onChoose({ action, person })}
                  >
                    {ACTION_LABEL[action]}
                  </Button>
                ))}
              </div>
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
    <PageShell title="Nhân sự" wide fill growOnNarrow>
      <p className="mb-3 shrink-0 text-muted-foreground">
        Tiếp nhận, chuyển phòng và cho nghỉ việc. Nhân viên IT và tài khoản đặc quyền do quản trị IT xử lý nên không có ở đây.
      </p>
      {!nobody && (
        <div className="mb-3 flex shrink-0 flex-wrap items-center gap-3">
          <label className="flex items-center gap-2">
            Tìm
            <Input ref={search} type="search" className="w-64 max-w-full" placeholder="Mã nhân viên hoặc họ tên" maxLength={SEARCH_MAX_CHARS} value={q} onChange={(event) => changeFilter({ q: event.target.value })} />
          </label>
          <FilterChips chips={q ? [{ id: "q", label: `Tìm: ${q}` }] : []} onRemove={() => changeFilter({ q: "" })} onClear={clearFilters} fallbackFocus={search} hideClearAll={noMatch} />
        </div>
      )}
      {people.isPending && <TableSkeleton columns={6} />}
      {people.isError && <ErrorState error={people.error} onRetry={() => void people.refetch()} />}
      {noMatch && <NoMatchState subject="nhân viên" onClear={clearFilters} />}
      {nobody && <EmptyState title="Không có nhân viên nào bạn thao tác được." />}
      {items.length > 0 && <PeopleTable items={items} busy={people.isPlaceholderData} onChoose={setChosen} />}
      {people.isSuccess && (
        <Pager page={page} pageSize={pageSize} total={total} onPageChange={goToPage} onPageSizeChange={setPageSize} loading={people.isPlaceholderData} />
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
