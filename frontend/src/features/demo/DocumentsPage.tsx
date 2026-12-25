import { useRef } from "react";
import type { DemoCompany, DemoDocument } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { FilterPanel } from "@/components/FilterPanel";
import { ListBody } from "@/components/ListBody";
import { PageHeader, PageShell } from "@/components/PageShell";
import { PersonSearch } from "@/components/PersonSearch";
import { EmptyState } from "@/components/States";
import { Select } from "@/components/ui/input";
import { RowLink, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { labelFrom } from "@/lib/labels";
import { demoDocumentPath } from "@/lib/routes";
import { useClearFilters, useFilterUpdate, useListPaging, useSearchParamValues } from "@/lib/useSearchParam";
import {
  KIND_LABEL,
  matches,
  pageOf,
  personName,
  readersText,
  useCompany,
  useDocuments,
  VISIBILITY_LABEL,
} from "./company";

const FILTER_PARAMS = ["q", "visibility"] as const;
const WIDE_ONLY = "max-md:hidden";

function DocumentTable({ items, company }: { items: DemoDocument[]; company: DemoCompany | undefined }) {
  return (
    <Table label="Tài liệu nội bộ">
      <thead>
        <tr>
          <TableHead>Mã</TableHead>
          <TableHead>Tiêu đề</TableHead>
          <TableHead className={WIDE_ONLY}>Loại</TableHead>
          <TableHead className={WIDE_ONLY}>Ai đọc được</TableHead>
          <TableHead className={WIDE_ONLY}>Phụ trách</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((document) => (
          <TableRow key={document.code}>
            <TableCell className="whitespace-nowrap tabular-nums">
              <RowLink to={demoDocumentPath(document.code)} fullText={document.title}>
                {document.code}
              </RowLink>
            </TableCell>
            <TableCell className="w-full max-w-0 max-md:py-1">
              <TruncatedText text={document.title} />
              <span className="block text-xs text-muted-foreground md:hidden">{readersText(document, company)}</span>
            </TableCell>
            <TableCell className={`${WIDE_ONLY} whitespace-nowrap`}>{labelFrom(KIND_LABEL, document.kind)}</TableCell>
            <TableCell className={`${WIDE_ONLY} whitespace-nowrap`}>{readersText(document, company)}</TableCell>
            <TableCell className={`${WIDE_ONLY} whitespace-nowrap`}>
              {company && personName(company, document.owner_code)}
            </TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}

export function DocumentsPage() {
  const { q, visibility } = useSearchParamValues(FILTER_PARAMS);
  const paging = useListPaging();
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const search = useRef<HTMLInputElement>(null);
  const company = useCompany();
  const documents = useDocuments((all) =>
    pageOf(
      all.filter((d) => matches(q, d.code, d.title) && (!visibility || d.visibility === visibility)),
      paging,
    ),
  );
  const chips = [
    ...(q ? [{ id: "q", label: `Tìm: ${q}` }] : []),
    ...(visibility ? [{ id: "visibility", label: `Phạm vi: ${labelFrom(VISIBILITY_LABEL, visibility)}` }] : []),
  ];
  return (
    <PageShell fill growOnNarrow>
      <PageHeader
        title="Tài liệu nội bộ"
        description="Toàn bộ kho tài liệu trợ lý tra cứu, kể cả tài liệu hạn chế. Khi chat, trợ lý chỉ dùng tài liệu mà người hỏi được đọc."
      >
        <FilterPanel active={chips.length}>
          <PersonSearch
            inputRef={search}
            placeholder="Mã hoặc tiêu đề"
            value={q}
            onChange={(value) => changeFilter({ q: value })}
          />
          <label className="flex items-center gap-2">
            Phạm vi
            <Select value={visibility} onChange={(event) => changeFilter({ visibility: event.target.value })}>
              <option value="">Tất cả</option>
              {Object.entries(VISIBILITY_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </label>
        </FilterPanel>
      </PageHeader>
      <FilterChips
        chips={chips}
        onRemove={(id) => changeFilter({ [id]: "" })}
        onClear={clearFilters}
        fallbackFocus={search}
        hideClearAll={documents.data?.total === 0}
        className="px-(--page-gutter) pb-2"
      />
      <ListBody
        list={documents}
        columns={5}
        paging={paging}
        filters={{ active: chips.length > 0, subject: "tài liệu", onClear: clearFilters }}
        empty={<EmptyState title="Máy chủ này không có thư mục tài liệu." />}
      >
        {(items) => <DocumentTable items={items} company={company.data} />}
      </ListBody>
    </PageShell>
  );
}
