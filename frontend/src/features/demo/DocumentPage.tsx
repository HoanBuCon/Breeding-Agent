import { useLocation, useParams } from "react-router-dom";
import { PageShell } from "@/components/PageShell";
import { Fact, Facts, FieldHeading, PANEL_SECTION, RecordHeader, RecordLayout } from "@/components/RecordLayout";
import { DetailSkeleton, ErrorState, RestrictedState } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { listReturnFrom } from "@/lib/breadcrumb";
import { labelFrom } from "@/lib/labels";
import { BACK_TO } from "@/lib/routes";
import { canRead, DEMO_ONLY_HINT, KIND_LABEL, personName, readersText, useCompany, useDocuments } from "./company";
import { DocumentText } from "./DocumentText";

const formatDate = (value: string) => value.split("-").reverse().join("/");

export function DocumentPage() {
  const { code = "" } = useParams();
  const { state } = useLocation();
  const documents = useDocuments();
  const company = useCompany();
  const back = {
    ...BACK_TO.demoDocuments,
    to: listReturnFrom(state, BACK_TO.demoDocuments.to) ?? BACK_TO.demoDocuments.to,
  };
  const document = documents.data?.find((item) => item.code === code);
  if (!document)
    return (
      <PageShell>
        {documents.isPending && <DetailSkeleton />}
        {documents.isError && (
          <ErrorState error={documents.error} onRetry={() => void documents.refetch()} backTo={back} />
        )}
        {documents.isSuccess && <RestrictedState title="Không tìm thấy" hint={DEMO_ONLY_HINT} backTo={back} />}
      </PageShell>
    );
  const readers = company.data?.people.filter(
    (person) => person.employment_status === "active" && canRead(person, document),
  );
  return (
    <RecordLayout
      header={
        <RecordHeader
          subject={document.title}
          badges={document.visibility === "restricted" && <Badge tone="warning">Hạn chế</Badge>}
        />
      }
      panelLabel="Thông tin tài liệu"
      panel={
        <section className={PANEL_SECTION} aria-label="Thuộc tính">
          <Facts>
            <Fact label="Loại">{labelFrom(KIND_LABEL, document.kind)}</Fact>
            <Fact label="Ai đọc được">{readersText(document, company.data)}</Fact>
            {readers && <Fact label="Số nhân viên đọc được">{readers.length}</Fact>}
            {company.data && <Fact label="Phụ trách">{personName(company.data, document.owner_code)}</Fact>}
            <Fact label="Phiên bản">{document.version}</Fact>
            <Fact label="Hiệu lực từ">{formatDate(document.effective_date)}</Fact>
          </Facts>
        </section>
      }
    >
      {document.sections.map((section) => (
        <section key={section.number} className="max-w-3xl">
          <FieldHeading>
            {section.heading}{" "}
            <span className="font-normal text-muted-foreground tabular-nums">mục {section.number}</span>
          </FieldHeading>
          <DocumentText text={section.text} />
        </section>
      ))}
    </RecordLayout>
  );
}
