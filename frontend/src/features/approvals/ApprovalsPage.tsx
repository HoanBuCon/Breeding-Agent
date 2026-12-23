import { useQuery } from "@tanstack/react-query";
import { type KeyboardEvent } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { ApprovalList, ApprovalsFilter } from "@/api/types";
import { useMe } from "@/features/auth/session";
import { ListBody } from "@/components/ListBody";
import { RowLinkEntry, RowList } from "@/components/Lists";
import { PageHeader, PageShell } from "@/components/PageShell";
import { EmptyState } from "@/components/States";
import { ApprovalStatusBadge } from "@/components/TicketBadges";
import { Badge } from "@/components/ui/badge";
import { RowLink, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
import { approvalActionLabel, PROCESSED_APPROVAL_STATUSES, verificationLabel } from "@/lib/labels";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { approvalPath, BACK_TO } from "@/lib/routes";
import { LIST_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { useFilterUpdate, useListPaging, useSearchParam } from "@/lib/useSearchParam";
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

type OwnTab = (typeof TABS)[number];
type Tab = OwnTab | typeof DEPARTMENT_TAB;
type TabId = Tab["id"];

interface ApprovalTabsProps {
  tabs: readonly Tab[];
  active: TabId;
  onChange: (tab: TabId) => void;
}

function ApprovalTabs({ tabs, active, onChange }: ApprovalTabsProps) {
  const move = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const target = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1 }[event.key];
    if (target === undefined) return;
    event.preventDefault();
    const next = tabs[(target + tabs.length) % tabs.length]!;
    onChange(next.id);
    document.getElementById(`approvals-tab-${next.id}`)?.focus();
  };
  return (
    <div
      role="tablist"
      aria-label="Trạng thái yêu cầu"
      className="flex shrink-0 gap-4 border-b border-border px-(--page-gutter)"
    >
      {tabs.map((tab, index) => {
        const selected = tab.id === active;
        return (
          <button
            key={tab.id}
            id={`approvals-tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls="approvals-panel"
            tabIndex={selected ? 0 : -1}
            className={
              selected
                ? "-mb-px border-b-2 border-primary h-8 font-medium text-foreground pointer-coarse:min-h-11"
                : "-mb-px border-b-2 border-transparent h-8 text-muted-foreground hover:text-foreground pointer-coarse:min-h-11"
            }
            onClick={() => onChange(tab.id)}
            onKeyDown={(event) => move(event, index)}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}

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
              {item.requester_name} <span className="text-muted-foreground tabular-nums">({item.requester_code})</span>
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
  const tabs: readonly Tab[] = typeof me?.department_pending === "number" ? [...TABS, DEPARTMENT_TAB] : TABS;
  const tab = tabs.find((entry) => entry.id === tabParam) ?? TABS[0];
  const changeFilter = useFilterUpdate();
  return (
    <PageShell fill growOnNarrow>
      <PageHeader title="Yêu cầu phê duyệt" />
      <ApprovalTabs tabs={tabs} active={tab.id} onChange={(id) => changeFilter({ tab: id === TABS[0].id ? "" : id })} />
      <div
        role="tabpanel"
        id="approvals-panel"
        className="flex min-h-0 flex-1 flex-col"
        aria-labelledby={`approvals-tab-${tab.id}`}
      >
        {tab.id === "department" ? <DepartmentRequests /> : <OwnApprovals tab={tab} />}
      </div>
    </PageShell>
  );
}
