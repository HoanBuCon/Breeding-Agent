import { Link, useLocation, useParams } from "react-router-dom";
import type { DemoScenario } from "@/api/types";
import { PageShell } from "@/components/PageShell";
import { EmploymentBadge } from "@/components/PersonBadges";
import {
  Fact,
  Facts,
  FieldHeading,
  HeaderFact,
  PANEL_SECTION,
  RecordHeader,
  RecordLayout,
} from "@/components/RecordLayout";
import { DetailSkeleton, ErrorState, RestrictedState } from "@/components/States";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { listReturnFrom } from "@/lib/breadcrumb";
import { formatDateTime } from "@/lib/format";
import { grantSourceLabel, roleLabel } from "@/lib/labels";
import { BACK_TO, demoDocumentPath, demoPersonPath, phonePath } from "@/lib/routes";
import {
  accountText,
  canRead,
  DEMO_ONLY_HINT,
  departmentName,
  personName,
  resourceOf,
  useCompany,
  useDocuments,
} from "./company";
import { dutiesOf } from "./duties";

function Scenario({ scenario }: { scenario: DemoScenario }) {
  const toast = useToast();
  const { say } = scenario;
  const copy = async (text: string) => {
    await navigator.clipboard.writeText(text);
    toast.show({ message: "Đã chép câu hỏi mẫu." });
  };
  return (
    <li className="flex flex-col gap-1 border-b border-border py-2 last:border-b-0">
      <p>
        <span className="font-medium">{scenario.title}</span>{" "}
        {!scenario.signed_in && <span className="text-muted-foreground">(chat khi chưa đăng nhập)</span>}
      </p>
      {say && (
        <div className="flex items-start justify-between gap-4 rounded-md bg-muted px-3 py-2">
          <p>{say}</p>
          <Button variant="ghost" size="row" onClick={() => void copy(say)}>
            Chép
          </Button>
        </div>
      )}
      {scenario.steps.length > 0 && (
        <ol className="list-decimal pl-6">
          {scenario.steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      )}
      <p className="text-muted-foreground">Kết quả: {scenario.expect}</p>
    </li>
  );
}

export function PersonPage() {
  const { code = "" } = useParams();
  const { state } = useLocation();
  const company = useCompany();
  const documents = useDocuments();
  const back = { ...BACK_TO.demoRights, to: listReturnFrom(state, BACK_TO.demoRights.to) ?? BACK_TO.demoRights.to };
  const person = company.data?.people.find((item) => item.employee_code === code);
  if (!company.data || !person)
    return (
      <PageShell>
        {company.isPending && <DetailSkeleton />}
        {company.isError && <ErrorState error={company.error} onRetry={() => void company.refetch()} backTo={back} />}
        {company.isSuccess && <RestrictedState title="Không tìm thấy" hint={DEMO_ONLY_HINT} backTo={back} />}
      </PageShell>
    );
  const restricted = documents.data?.filter((d) => d.visibility === "restricted" && canRead(person, d)) ?? [];
  return (
    <RecordLayout
      header={
        <RecordHeader
          subject={person.full_name}
          badges={<EmploymentBadge status={person.employment_status} />}
          facts={
            <>
              <HeaderFact label="Vai trò">{roleLabel(person.role)}</HeaderFact>
              <HeaderFact label="Tài khoản">{accountText(person)}</HeaderFact>
            </>
          }
          action={
            person.phone_token && (
              <Button asChild variant="secondary">
                <a href={phonePath(person.phone_token)} target="_blank" rel="noreferrer">
                  Mở điện thoại
                </a>
              </Button>
            )
          }
        />
      }
      panelLabel="Hồ sơ và quyền"
      panel={
        <>
          <section className={PANEL_SECTION} aria-label="Hồ sơ">
            <Facts>
              <Fact label="Chức danh">{person.title}</Fact>
              <Fact label="Phòng ban">{departmentName(company.data, person.department_code)}</Fact>
              <Fact label="Quản lý trực tiếp">
                {person.manager_code ? (
                  <Link to={demoPersonPath(person.manager_code)} className="link">
                    {personName(company.data, person.manager_code)}
                  </Link>
                ) : (
                  "Không có"
                )}
              </Fact>
              <Fact label="Tên đăng nhập">{person.username ?? "Chưa cấp"}</Fact>
              <Fact label="Email">{person.email}</Fact>
            </Facts>
          </section>
          <section className={PANEL_SECTION}>
            <FieldHeading>Nhóm quyền và tài nguyên</FieldHeading>
            {person.grants.length === 0 && <p className="text-cell text-muted-foreground">Không có quyền nào.</p>}
            <ul className="flex flex-col gap-1 text-cell">
              {person.grants.map((grant) => (
                <li key={grant.group_code}>
                  {resourceOf(company.data, grant.resource_code)?.name ?? grant.group_name}
                  <span className="block text-xs text-muted-foreground">
                    {grant.resource_code && `${grant.resource_code}, `}
                    {grantSourceLabel(grant.granted_via)}
                    {grant.expires_at && `, hết hạn ${formatDateTime(grant.expires_at)}`}
                  </span>
                </li>
              ))}
            </ul>
          </section>
          {restricted.length > 0 && person.employment_status === "active" && (
            <section className={PANEL_SECTION}>
              <FieldHeading>Tài liệu hạn chế đọc được</FieldHeading>
              <ul className="flex flex-col gap-1 text-cell">
                {restricted.map((document) => (
                  <li key={document.code}>
                    <Link to={demoDocumentPath(document.code)} className="link">
                      {document.code}
                    </Link>{" "}
                    {document.title}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      }
    >
      {person.purpose && (
        <section className="max-w-3xl">
          <FieldHeading>Mô tả</FieldHeading>
          <p>{person.purpose}</p>
        </section>
      )}
      <section className="max-w-3xl">
        <FieldHeading>Quyền nghiệp vụ</FieldHeading>
        <ul className="list-disc pl-6">
          {dutiesOf(person, company.data).map((duty) => (
            <li key={duty}>{duty}</li>
          ))}
        </ul>
      </section>
      {person.scenarios.length > 0 && (
        <section className="max-w-3xl">
          <FieldHeading>Kịch bản nên thử</FieldHeading>
          <ul>
            {person.scenarios.map((scenario) => (
              <Scenario key={scenario.title} scenario={scenario} />
            ))}
          </ul>
        </section>
      )}
    </RecordLayout>
  );
}
