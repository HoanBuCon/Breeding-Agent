import { useRef } from "react";
import type { DemoPerson } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { ListBody } from "@/components/ListBody";
import { PageHeader, PageShell } from "@/components/PageShell";
import { EmploymentBadge } from "@/components/PersonBadges";
import { PersonSearch } from "@/components/PersonSearch";
import { EmptyState } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Table, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { phonePath } from "@/lib/routes";
import { useClearFilters, useFilterUpdate, useListPaging, useSearchParamValues } from "@/lib/useSearchParam";
import { departmentName, matchesPerson, pageOf, useCompany } from "./company";

const FILTER_PARAMS = ["q"] as const;
const WIDE_ONLY = "max-md:hidden";

type PhoneRow = DemoPerson & { department_name: string };

function PhoneTable({ items }: { items: PhoneRow[] }) {
  return (
    <Table label="Điện thoại của nhân sự">
      <thead>
        <tr>
          <TableHead>Họ tên</TableHead>
          <TableHead className={WIDE_ONLY}>Mã</TableHead>
          <TableHead className={WIDE_ONLY}>Phòng ban</TableHead>
          <TableHead className={WIDE_ONLY}>Chức danh</TableHead>
          <TableHead className={WIDE_ONLY}>Trạng thái</TableHead>
          <TableHead>Thao tác</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((person) => (
          <TableRow key={person.employee_code}>
            <TableCell className="max-md:py-1">
              {person.full_name}
              <span className="block text-xs text-muted-foreground md:hidden">
                {person.employee_code}, {person.department_name}
              </span>
            </TableCell>
            <TableCell className={`${WIDE_ONLY} tabular-nums`}>{person.employee_code}</TableCell>
            <TableCell className={WIDE_ONLY}>{person.department_name}</TableCell>
            <TableCell className={WIDE_ONLY}>{person.title}</TableCell>
            <TableCell className={WIDE_ONLY}>
              <EmploymentBadge status={person.employment_status} />
            </TableCell>
            <TableCell className="whitespace-nowrap">
              {person.phone_token ? (
                <Button asChild variant="ghost" size="row">
                  <a
                    href={phonePath(person.phone_token)}
                    target="_blank"
                    rel="noreferrer"
                    aria-label={`Mở điện thoại của ${person.full_name}`}
                  >
                    Mở điện thoại
                  </a>
                </Button>
              ) : (
                <span className="text-muted-foreground">Chưa đăng ký</span>
              )}
            </TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}

export function PhonesPage() {
  const { q } = useSearchParamValues(FILTER_PARAMS);
  const paging = useListPaging();
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const search = useRef<HTMLInputElement>(null);
  const phones = useCompany((company) =>
    pageOf(
      company.people
        .filter((person) => matchesPerson(q, person))
        .map((person) => ({ ...person, department_name: departmentName(company, person.department_code) })),
      paging,
    ),
  );
  return (
    <PageShell fill growOnNarrow>
      <PageHeader
        title="Danh sách điện thoại"
        description="Điện thoại mô phỏng của từng người: nơi nhận mã OTP, mật khẩu tạm và thông báo. Mỗi máy mở ở một tab mới."
      >
        <PersonSearch inputRef={search} value={q} onChange={(value) => changeFilter({ q: value })} />
      </PageHeader>
      <FilterChips
        chips={q ? [{ id: "q", label: `Tìm: ${q}` }] : []}
        onRemove={clearFilters}
        onClear={clearFilters}
        fallbackFocus={search}
        hideClearAll
        className="px-(--page-gutter) pb-2"
      />
      <ListBody
        list={phones}
        columns={6}
        paging={paging}
        filters={{ active: Boolean(q), subject: "nhân viên", onClear: clearFilters }}
        empty={<EmptyState title="Chưa có nhân viên nào." />}
      >
        {(items) => <PhoneTable items={items} />}
      </ListBody>
    </PageShell>
  );
}
