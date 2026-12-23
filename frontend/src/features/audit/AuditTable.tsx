import { Ban, ChevronDown, ChevronRight, CircleCheck, CircleX, type LucideIcon } from "lucide-react";
import { Fragment, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import type { AuditEntry, AuditOutcome } from "@/api/types";
import { Tooltip } from "@/components/ui/tooltip";
import { StatusMark } from "@/components/TicketBadges";
import type { BadgeTone } from "@/components/ui/badge";
import { SortableTableHead, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
import { channelLabel } from "@/lib/labels";
import { deskTicketPath, tracePath } from "@/lib/routes";
import type { SortOrder } from "@/lib/sort";
import { LIST_QUERY, NARROW_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { cn } from "@/lib/utils";
import { actionLabel, actorTypeLabel, detailText, outcomeLabel, policyModeLabel, targetTypeLabel } from "./labels";

const OUTCOME_APPEARANCE: Record<AuditOutcome, { tone: BadgeTone; icon: LucideIcon }> = {
  success: { tone: "success", icon: CircleCheck },
  denied: { tone: "warning", icon: Ban },
  error: { tone: "danger", icon: CircleX },
};
const COLUMN_COUNT = 9;
/** A phone keeps when, who with what, and how it ended; the opened row holds the rest. */
const NARROW_COLUMN_COUNT = 4;
/** Up to a small desktop the channel and the rules are only in the opened row. */
const MEDIUM_COLUMN_COUNT = 7;

type TableSize = "narrow" | "medium" | "wide";
const COLUMNS: Record<TableSize, number> = {
  narrow: NARROW_COLUMN_COUNT,
  medium: MEDIUM_COLUMN_COUNT,
  wide: COLUMN_COUNT,
};
const DENSE_CELLS = "[&_td]:px-2 [&_th]:px-2";
const TIGHT_CELLS = "[&_td]:px-1 [&_th]:px-1";
const PERSON_CELL = "max-w-36 2xl:max-w-56";
const NO_VALUE = "Không có";

export function OutcomeBadge({ outcome }: { outcome: AuditOutcome }) {
  const { tone, icon } = OUTCOME_APPEARANCE[outcome];
  return <StatusMark appearance={{ tone, icon }}>{outcomeLabel(outcome)}</StatusMark>;
}

function actorText(entry: AuditEntry): string {
  const type = actorTypeLabel(entry.actor_type);
  if (!entry.actor_code) return type;
  return entry.actor_type === "agent"
    ? `${type} cho ${entry.actor_name} (${entry.actor_code})`
    : `${entry.actor_name} (${entry.actor_code})`;
}

function targetText(entry: AuditEntry): string {
  const type = targetTypeLabel(entry.target_type);
  return entry.target_ref ? `${type} ${entry.target_ref}` : type;
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex gap-2">
      <dt className="shrink-0 text-muted-foreground">{label}:</dt>
      <dd className="min-w-0 break-words whitespace-pre-wrap">{children}</dd>
    </div>
  );
}

/** Plain text only: `details` is free-form, so nothing in it is ever rendered as markup. */
function DetailsPanel({ entry, id, columns }: { entry: AuditEntry; id: string; columns: number }) {
  const pairs = Object.entries(entry.details);
  return (
    <tr id={id}>
      <td colSpan={columns} className="border-b border-border bg-muted px-(--page-gutter) py-2">
        <dl className="flex flex-col gap-1">
          <Detail label="Mã hành động">{entry.action}</Detail>
          <Detail label="Kênh">{channelLabel(entry.channel)}</Detail>
          <Detail label="Đối tượng">{targetText(entry)}</Detail>
          {entry.rule_ids.length > 0 && <Detail label="Quy tắc">{entry.rule_ids.join(", ")}</Detail>}
          <Detail label="Chế độ chính sách">{policyModeLabel(entry.policy_mode)}</Detail>
          {entry.conversation_public_id && (
            <Detail label="Hội thoại">
              <Link to={tracePath(entry.conversation_public_id)} className="font-medium hover:underline">
                {entry.conversation_public_id}
              </Link>
            </Detail>
          )}
          {pairs.length === 0 && <Detail label="Dữ liệu kèm theo">{NO_VALUE}</Detail>}
          {pairs.map(([key, value]) => (
            <Detail key={key} label={key}>
              {detailText(value)}
            </Detail>
          ))}
        </dl>
      </td>
    </tr>
  );
}

interface AuditRowProps {
  entry: AuditEntry;
  size: TableSize;
  open: boolean;
  onToggle: () => void;
}

function AuditRow({ entry, size, open, onToggle }: AuditRowProps) {
  const narrow = size === "narrow";
  const wide = size === "wide";
  const detailsId = `audit-details-${entry.id}`;
  const Chevron = open ? ChevronDown : ChevronRight;
  const action = (
    <TruncatedText text={actionLabel(entry.action)} className={narrow ? undefined : "max-w-40 2xl:max-w-64"} />
  );
  return (
    <Fragment>
      <TableRow>
        <TableCell className={cn("tabular-nums", !narrow && "whitespace-nowrap")}>
          <time dateTime={entry.ts}>{formatDateTime(entry.ts)}</time>
        </TableCell>
        <TableCell className={narrow ? "w-full max-w-0" : undefined}>
          <TruncatedText text={actorText(entry)} className={narrow ? undefined : PERSON_CELL} />
          {narrow && action}
        </TableCell>
        {!narrow && (
          <>
            {wide && <TableCell className="whitespace-nowrap">{channelLabel(entry.channel)}</TableCell>}
            <TableCell>{action}</TableCell>
            <TableCell>
              <TruncatedText text={targetText(entry)} className={PERSON_CELL} />
            </TableCell>
          </>
        )}
        <TableCell>
          <OutcomeBadge outcome={entry.outcome} />
        </TableCell>
        {!narrow && (
          <>
            {wide && (
              <TableCell>
                <TruncatedText text={entry.rule_ids.join(", ")} className="max-w-22 2xl:max-w-56" />
              </TableCell>
            )}
            <TableCell className="whitespace-nowrap tabular-nums">
              {entry.ticket_number && (
                <Link to={deskTicketPath(entry.ticket_number)} className="font-medium hover:underline">
                  {entry.ticket_number}
                </Link>
              )}
            </TableCell>
          </>
        )}
        <TableCell>
          <Tooltip content={open ? "Ẩn chi tiết" : "Xem chi tiết"}>
            <button
              type="button"
              aria-expanded={open}
              aria-controls={open ? detailsId : undefined}
              aria-label={`Chi tiết bản ghi ${entry.id}`}
              onClick={onToggle}
              className="inline-flex size-6 items-center justify-center rounded-sm hover:bg-selected pointer-coarse:size-11"
            >
              <Chevron className="size-4" aria-hidden />
            </button>
          </Tooltip>
        </TableCell>
      </TableRow>
      {open && <DetailsPanel entry={entry} id={detailsId} columns={COLUMNS[size]} />}
    </Fragment>
  );
}

interface AuditTableProps {
  items: readonly AuditEntry[];
  busy: boolean;
  order: SortOrder;
  onToggleOrder: () => void;
}

export function AuditTable({ items, busy, order, onToggleOrder }: AuditTableProps) {
  const narrow = useMediaQuery(NARROW_QUERY);
  const belowWide = useMediaQuery(LIST_QUERY);
  const size: TableSize = narrow ? "narrow" : belowWide ? "medium" : "wide";
  const [openIds, setOpenIds] = useState<ReadonlySet<number>>(new Set());
  const toggle = (id: number) =>
    setOpenIds((previous) => {
      const next = new Set(previous);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  return (
    <Table label="Nhật ký kiểm toán" busy={busy} className={narrow ? TIGHT_CELLS : DENSE_CELLS}>
      <thead>
        <tr>
          <SortableTableHead direction={order} onSort={onToggleOrder} numeric={false}>
            Thời điểm
          </SortableTableHead>
          <TableHead>Tác nhân</TableHead>
          {size === "wide" && <TableHead>Kênh</TableHead>}
          {!narrow && <TableHead>Hành động</TableHead>}
          {!narrow && <TableHead>Đối tượng</TableHead>}
          <TableHead>Kết quả</TableHead>
          {size === "wide" && <TableHead>Quy tắc</TableHead>}
          {!narrow && <TableHead>Ticket</TableHead>}
          <TableHead>
            <span className="sr-only">Chi tiết</span>
          </TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((entry) => (
          <AuditRow
            key={entry.id}
            entry={entry}
            size={size}
            open={openIds.has(entry.id)}
            onToggle={() => toggle(entry.id)}
          />
        ))}
      </tbody>
    </Table>
  );
}
