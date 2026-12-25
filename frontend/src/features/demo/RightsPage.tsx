import { ChevronDown, ChevronRight } from "lucide-react";
import { Fragment, useRef, useState } from "react";
import type { DemoCompany, DemoPerson, UserRole } from "@/api/types";
import { PageHeader, PageShell } from "@/components/PageShell";
import { EmploymentBadge } from "@/components/PersonBadges";
import { PersonSearch } from "@/components/PersonSearch";
import { ErrorState, NoMatchState, TableSkeleton } from "@/components/States";
import { TabList, type TabItem } from "@/components/Tabs";
import { Badge } from "@/components/ui/badge";
import { RowLink, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { labelFrom, roleLabel } from "@/lib/labels";
import { demoPersonPath } from "@/lib/routes";
import { useSearchParam } from "@/lib/useSearchParam";
import {
  DEMO_ONLY_HINT,
  departmentName,
  grantRule,
  matchesPerson,
  personName,
  SENSITIVITY_LABEL,
  useCompany,
} from "./company";
import { POSITION_DUTIES, ROLE_DUTIES } from "./duties";

const WIDE_ONLY = "max-lg:hidden";
type View = "people" | "resources" | "roles";
const VIEWS: readonly TabItem<View>[] = [
  { id: "people", label: "Theo phòng ban" },
  { id: "resources", label: "Theo tài nguyên" },
  { id: "roles", label: "Theo vai trò" },
];
const POSITIONS: Record<keyof typeof POSITION_DUTIES, string> = {
  head: "Trưởng phòng",
  owner: "Chủ sở hữu tài nguyên",
  manager: "Quản lý trực tiếp",
  director: "Giám đốc",
  privileged: "Tài khoản đặc quyền",
};

const resourcesOf = (person: DemoPerson) =>
  person.grants.flatMap((grant) => (grant.resource_code ? [grant.resource_code] : [])).join(", ");

function PersonRow({ person }: { person: DemoPerson }) {
  return (
    <TableRow>
      <TableCell className="max-md:py-1">
        <span className="block pl-6">
          <RowLink to={demoPersonPath(person.employee_code)} fullText={person.purpose ?? person.full_name}>
            {person.full_name}
          </RowLink>{" "}
          <span className="text-muted-foreground tabular-nums">{person.employee_code}</span>{" "}
          {person.is_head && <Badge>Đứng đầu</Badge>}
          <span className="block text-xs text-muted-foreground lg:hidden">
            {person.title}, {roleLabel(person.role)}
          </span>
        </span>
      </TableCell>
      <TableCell className={WIDE_ONLY}>{person.title}</TableCell>
      <TableCell className={`${WIDE_ONLY} whitespace-nowrap`}>{roleLabel(person.role)}</TableCell>
      <TableCell className={`${WIDE_ONLY} w-1/3 max-w-0`}>
        <TruncatedText text={resourcesOf(person)} />
      </TableCell>
      <TableCell className={`${WIDE_ONLY} whitespace-nowrap`}>
        <EmploymentBadge status={person.employment_status} />
      </TableCell>
    </TableRow>
  );
}

/** Departments, their heads, then everybody else of the department. */
function PeopleTree({ company, q, onClear }: { company: DemoCompany; q: string; onClear: () => void }) {
  const [closed, setClosed] = useState<ReadonlySet<string>>(new Set());
  const branches = company.departments
    .map((department) => ({
      ...department,
      people: company.people
        .filter((person) => person.department_code === department.code && matchesPerson(q, person))
        .sort((a, b) => Number(b.is_head) - Number(a.is_head)),
    }))
    .filter((branch) => branch.people.length > 0);
  if (branches.length === 0) return <NoMatchState subject="nhân viên" onClear={onClear} />;
  const toggle = (code: string) =>
    setClosed((current) => {
      const next = new Set(current);
      if (!next.delete(code)) next.add(code);
      return next;
    });
  return (
    <Table label="Nhân sự theo phòng ban">
      <thead>
        <tr>
          <TableHead>Phòng ban và nhân sự</TableHead>
          <TableHead className={WIDE_ONLY}>Chức danh</TableHead>
          <TableHead className={WIDE_ONLY}>Vai trò</TableHead>
          <TableHead className={WIDE_ONLY}>Mã quyền đang có</TableHead>
          <TableHead className={WIDE_ONLY}>Trạng thái</TableHead>
        </tr>
      </thead>
      <tbody>
        {branches.map((branch) => {
          const open = !closed.has(branch.code);
          const Chevron = open ? ChevronDown : ChevronRight;
          return (
            <Fragment key={branch.code}>
              <TableRow>
                <TableCell colSpan={5}>
                  <button
                    type="button"
                    aria-expanded={open}
                    onClick={() => toggle(branch.code)}
                    className="flex min-h-6 cursor-pointer items-center gap-2 font-semibold pointer-coarse:min-h-11"
                  >
                    <Chevron className="size-4" aria-hidden /> {branch.name}
                    <span className="font-normal text-muted-foreground tabular-nums">{branch.people.length} người</span>
                  </button>
                </TableCell>
              </TableRow>
              {open && branch.people.map((person) => <PersonRow key={person.employee_code} person={person} />)}
            </Fragment>
          );
        })}
      </tbody>
    </Table>
  );
}

function ResourceTable({ company }: { company: DemoCompany }) {
  const holders = (code: string) =>
    company.people.filter((person) => person.grants.some((grant) => grant.resource_code === code)).length;
  return (
    <Table label="Tài nguyên và cách cấp quyền">
      <thead>
        <tr>
          <TableHead>Mã quyền</TableHead>
          <TableHead>Tài nguyên</TableHead>
          <TableHead className={WIDE_ONLY}>Phòng ban</TableHead>
          <TableHead className={WIDE_ONLY}>Mức</TableHead>
          <TableHead className={WIDE_ONLY}>Cách cấp</TableHead>
          <TableHead className={WIDE_ONLY}>Chủ sở hữu</TableHead>
          <TableHead numeric className={WIDE_ONLY}>
            Số người có
          </TableHead>
        </tr>
      </thead>
      <tbody>
        {company.resources.map((resource) => (
          <TableRow key={resource.code}>
            <TableCell className="font-medium whitespace-nowrap">{resource.code}</TableCell>
            <TableCell className="max-md:py-1">
              {resource.name}
              <span className="block text-xs text-muted-foreground lg:hidden">
                {grantRule(resource)}. Chủ sở hữu: {personName(company, resource.owner_code)}
              </span>
            </TableCell>
            <TableCell className={WIDE_ONLY}>
              <TruncatedText text={departmentName(company, resource.department_code)} className="max-w-40" />
            </TableCell>
            <TableCell className={`${WIDE_ONLY} whitespace-nowrap`}>
              {labelFrom(SENSITIVITY_LABEL, resource.sensitivity)}
            </TableCell>
            <TableCell className={WIDE_ONLY}>{grantRule(resource)}</TableCell>
            <TableCell className={`${WIDE_ONLY} whitespace-nowrap`}>
              {personName(company, resource.owner_code)}
            </TableCell>
            <TableCell numeric className={WIDE_ONLY}>
              {holders(resource.code)}
            </TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}

function DutyRow({ name, duties }: { name: string; duties: readonly string[] }) {
  return (
    <TableRow>
      <TableCell className="py-2 align-top font-medium">{name}</TableCell>
      <TableCell className="py-2">
        {duties.map((duty) => (
          <p key={duty}>{duty}</p>
        ))}
      </TableCell>
    </TableRow>
  );
}

function RoleTable() {
  return (
    <Table label="Quyền nghiệp vụ theo vai trò và vị trí">
      <thead>
        <tr>
          <TableHead>Vai trò hoặc vị trí</TableHead>
          <TableHead>Quyền nghiệp vụ</TableHead>
        </tr>
      </thead>
      <tbody>
        {Object.entries(ROLE_DUTIES).map(([role, duties]) => (
          <DutyRow key={role} name={`Vai trò ${roleLabel(role as UserRole)}`} duties={duties} />
        ))}
        {Object.entries(POSITION_DUTIES).map(([position, duty]) => (
          <DutyRow key={position} name={POSITIONS[position as keyof typeof POSITIONS]} duties={[duty]} />
        ))}
      </tbody>
    </Table>
  );
}

export function RightsPage() {
  const [q, setQ] = useSearchParam("q");
  const [viewParam, setView] = useSearchParam("view");
  const view = VIEWS.find((item) => item.id === viewParam)?.id ?? "people";
  const search = useRef<HTMLInputElement>(null);
  const company = useCompany();
  return (
    <PageShell fill growOnNarrow>
      <PageHeader
        title="Cây phân quyền"
        description="Ai thuộc phòng nào, làm được việc gì và vào được tài nguyên nào. Mở tên một người để xem mô tả và kịch bản nên thử."
      >
        {view === "people" && <PersonSearch inputRef={search} value={q} onChange={setQ} />}
      </PageHeader>
      <TabList
        label="Cách xem"
        prefix="rights"
        tabs={VIEWS}
        active={view}
        onChange={(next) => setView(next === "people" ? "" : next)}
      />
      <div
        id="rights-panel"
        role="tabpanel"
        aria-labelledby={`rights-tab-${view}`}
        className="flex min-h-0 flex-1 flex-col"
      >
        {company.isPending && <TableSkeleton columns={5} />}
        {company.isError && (
          <ErrorState error={company.error} onRetry={() => void company.refetch()} notFoundHint={DEMO_ONLY_HINT} />
        )}
        {company.data && view === "people" && <PeopleTree company={company.data} q={q} onClear={() => setQ("")} />}
        {company.data && view === "resources" && <ResourceTable company={company.data} />}
        {company.data && view === "roles" && <RoleTable />}
      </div>
    </PageShell>
  );
}
