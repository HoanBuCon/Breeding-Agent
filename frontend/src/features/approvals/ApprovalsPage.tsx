import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { ApprovalList, ApprovalsFilter } from "@/api/types";
import { useMe } from "@/features/auth/session";
import { ListBody } from "@/components/ListBody";
import { RowLinkEntry, RowList } from "@/components/Lists";
import { PageHeader, PageShell } from "@/components/PageShell";
import { EmptyState } from "@/components/States";
import { TabList } from "@/components/Tabs";
import { ApprovalStatusBadge } from "@/components/TicketBadges";
import { Badge } from "@/components/ui/badge";
import { RowLink, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
import { approvalActionLabel, PROCESSED_APPROVAL_STATUSES, verificationLabel } from "@/lib/labels";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { approvalPath, BACK_TO } from "@/lib/routes";
import { LIST_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { useFilterUpdate, useListPaging, useSearchParam } from "@/lib/useSearchParam";
import { AccessHolders, RESOURCE_PARAM } from "./AccessHolders";
import { DepartmentRequests } from "./DepartmentRequests";

const TABS = [
  {
    id: "pending",
    label: "Chờ duyệt",
    status: ["pending"],
    empty: "Không có yêu cầu nào đang chờ bạn phê duyệt.",
    hint: "Yêu cầu mới sẽ xuất hiện ở đây và trên thanh điều hướng.",
  },
  {
    id: "done",
    label: "Đã xử lý",
    status: PROCESSED_APPROVAL_STATUSES,
    empty: "Bạn chưa xử lý yêu cầu nào.",
    hint: "Yêu cầu đã duyệt, từ chối hoặc hết hạn sẽ xuất hiện ở đây.",
  },
] as const;

const DEPARTMENT_TAB = { id: "department", label: "Của phòng tôi" } as const;

const HOLDERS_TAB = { id: "holders", label: "Người đang có quyền" } as const;

type OwnTab = (typeof TABS)[number];
type Tab = OwnTab | typeof DEPARTMENT_TAB | typeof HOLDERS_TAB;

interface ApprovalsProps {
  label: string;
  items: ApprovalList["items"];
  busy: boolean;
}

function ApprovalRows({ label, items, busy }: ApprovalsProps) {
  return (
    <RowList label={label} busy={busy}>
      {items.map((item) => (
        <RowLinkEntry key={item.approval_number} to={approvalPath(item.approval_number)}>
          <span className="flex flex-wrap items-center gap-x-3 text-cell">
            <span className="font-medium tabular-nums">{item.approval_number}</span>
            <ApprovalStatusBadge status={item.status} />
            <span>{approvalActionLabel(item.action_type)}</span>
          </span>
          <span className="line-clamp-2">{item.ticket_subject}</span>
          <span className="text-xs text-muted-foreground">
            {item.requester_name} ({item.requester_code}),{" "}
            {verificationLabel(item.requester_verification).toLowerCase()}, gửi {formatDateTime(item.created_at)}
          </span>
        </RowLinkEntry>
      ))}
    </RowList>
  );
}

function ApprovalTable({ label, items, busy }: ApprovalsProps) {
  return (
    <Table label={label} busy={busy}>
      <thead>
        <tr>
          <TableHead>Mã</TableHead>
          <TableHead>Loại yêu cầu</TableHead>
          <TableHead>Tiêu đề ticket</TableHead>
          <TableHead>Người yêu cầu</TableHead>
          <TableHead>Xác minh</TableHead>
          <TableHead>Trạng thái</TableHead>
          <TableHead numeric>Gửi lúc</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((item) => (
          <TableRow key={item.approval_number}>
            <TableCell className="whitespace-nowrap tabular-nums">
              <RowLink to={approvalPath(item.approval_number)} fullText={item.justification}>
                {item.approval_number}
              </RowLink>
            </TableCell>
            <TableCell className="whitespace-nowrap">{approvalActionLabel(item.action_type)}</TableCell>
            <TableCell className="w-full min-w-40 max-w-0">
              <TruncatedText text={item.ticket_subject} />
            </TableCell>
            <TableCell className="whitespace-nowrap">
              <span className="flex gap-1">
                <TruncatedText text={item.requester_name} className="max-w-56" />
                <span className="text-muted-foreground tabular-nums">({item.requester_code})</span>
              </span>
            </TableCell>
            <TableCell className="whitespace-nowrap">
              {/* Signing in is the usual case; a weaker level is what the approver should notice. */}
              {item.requester_verification === "session" ? (
                verificationLabel(item.requester_verification)
              ) : (
                <Badge>{verificationLabel(item.requester_verification)}</Badge>
              )}
            </TableCell>
            <TableCell>
              <ApprovalStatusBadge status={item.status} />
            </TableCell>
            <TableCell numeric className="whitespace-nowrap">
              {formatDateTime(item.created_at)}
            </TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}

function OwnApprovals({ tab }: { tab: OwnTab }) {
  const paging = useListPaging();
  const asList = useMediaQuery(LIST_QUERY);
  const filter: ApprovalsFilter = { status: tab.status, limit: paging.pageSize, offset: paging.offset };
  const approvals = useQuery({
    queryKey: queryKeys.approvalList(filter),
    queryFn: () => api.approvals(filter),
    placeholderData: keepRowsOfSameList<ApprovalList>(filter),
    refetchInterval: 30_000,
  });
  const label = `Danh sách yêu cầu: ${tab.label.toLowerCase()}`;
  return (
    <ListBody
      list={approvals}
      columns={7}
      paging={paging}
      backTo={BACK_TO.approvals}
      empty={<EmptyState title={tab.empty} hint={tab.hint} />}
    >
      {(items, busy) =>
        asList ? (
          <ApprovalRows label={label} items={items} busy={busy} />
        ) : (
          <ApprovalTable label={label} items={items} busy={busy} />
        )
      }
    </ListBody>
  );
}

export function ApprovalsPage() {
  const [tabParam] = useSearchParam("tab");
  const me = useMe().data;
  const tabs: readonly Tab[] = [
    ...TABS,
    ...(typeof me?.department_pending === "number" ? [DEPARTMENT_TAB] : []),
    ...(me?.owns_resources ? [HOLDERS_TAB] : []),
  ];
  const tab = tabs.find((entry) => entry.id === tabParam) ?? TABS[0];
  const changeFilter = useFilterUpdate();
  return (
    <PageShell fill growOnNarrow>
      <PageHeader title="Yêu cầu phê duyệt" />
      <TabList
        label="Trạng thái yêu cầu"
        prefix="approvals"
        tabs={tabs}
        active={tab.id}
        onChange={(id) => changeFilter({ tab: id === TABS[0].id ? "" : id, [RESOURCE_PARAM]: "" })}
      />
      <div
        role="tabpanel"
        id="approvals-panel"
        className="flex min-h-0 flex-1 flex-col"
        aria-labelledby={`approvals-tab-${tab.id}`}
      >
        {tab.id === "department" && <DepartmentRequests />}
        {tab.id === "holders" && <AccessHolders />}
        {"status" in tab && <OwnApprovals tab={tab} />}
      </div>
    </PageShell>
  );
}
