import { Ban, ChevronDown, ChevronRight, CircleCheck, CircleX, type LucideIcon } from "lucide-react";
import { Fragment, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import type { AuditEntry, AuditOutcome } from "@/api/types";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { SortableTableHead, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { channelLabel, formatDateTime } from "@/lib/format";
import type { SortOrder } from "@/lib/sort";
import { actionLabel, actorTypeLabel, detailText, outcomeLabel, policyModeLabel, targetTypeLabel } from "./labels";

const OUTCOME_APPEARANCE: Record<AuditOutcome, { tone: BadgeTone; icon: LucideIcon }> = {
  success: { tone: "success", icon: CircleCheck },
  denied: { tone: "warning", icon: Ban },
  error: { tone: "danger", icon: CircleX },
};
const COLUMN_COUNT = 9;
const DENSE_CELLS = "[&_td]:px-2 [&_th]:px-2";
const PERSON_CELL = "max-w-32 2xl:max-w-48";
const NO_VALUE = "Không có";

export function OutcomeBadge({ outcome }: { outcome: AuditOutcome }) {
  const { tone, icon: Icon } = OUTCOME_APPEARANCE[outcome];
  return (
    <Badge tone={tone} icon={<Icon className="size-3.5" aria-hidden />}>
      {outcomeLabel(outcome)}
    </Badge>
  );
}

function actorText(entry: AuditEntry): string {
  const type = actorTypeLabel(entry.actor_type);
  if (!entry.actor_code) return type;
  return entry.actor_type === "agent" ? `${type} cho ${entry.actor_name} (${entry.actor_code})` : `${entry.actor_name} (${entry.actor_code})`;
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
function DetailsPanel({ entry, id }: { entry: AuditEntry; id: string }) {
  const pairs = Object.entries(entry.details);
  return (
    <tr id={id}>
      <td colSpan={COLUMN_COUNT} className="border-b border-border bg-muted px-4 py-3">
        <dl className="flex flex-col gap-1">
          <Detail label="Mã hành động">{entry.action}</Detail>
          <Detail label="Chế độ chính sách">{policyModeLabel(entry.policy_mode)}</Detail>
          {entry.conversation_public_id && (
            <Detail label="Hội thoại">
              <Link to={`/desk/trace/${encodeURIComponent(entry.conversation_public_id)}`} className="text-primary hover:underline">
                {entry.conversation_public_id}
              </Link>
            </Detail>
          )}
          {pairs.length === 0 && <Detail label="Dữ liệu kèm theo">{NO_VALUE}</Detail>}
          {pairs.map(([key, value]) => (
            <Detail key={key} label={key}>{detailText(value)}</Detail>
          ))}
        </dl>
      </td>
    </tr>
  );
}

interface AuditRowProps {
  entry: AuditEntry;
  open: boolean;
  onToggle: () => void;
}

function AuditRow({ entry, open, onToggle }: AuditRowProps) {
  const detailsId = `audit-details-${entry.id}`;
  const Chevron = open ? ChevronDown : ChevronRight;
  return (
    <Fragment>
      <TableRow>
        <TableCell className="whitespace-nowrap tabular-nums">
          <time dateTime={entry.ts}>{formatDateTime(entry.ts)}</time>
        </TableCell>
        <TableCell>
          <TruncatedText text={actorText(entry)} className={PERSON_CELL} />
        </TableCell>
        <TableCell className="whitespace-nowrap">{channelLabel(entry.channel)}</TableCell>
        <TableCell>
          <TruncatedText text={actionLabel(entry.action)} className="max-w-40 2xl:max-w-64" />
        </TableCell>
        <TableCell>
          <TruncatedText text={targetText(entry)} className={PERSON_CELL} />
        </TableCell>
        <TableCell><OutcomeBadge outcome={entry.outcome} /></TableCell>
        <TableCell className="whitespace-nowrap">{entry.rule_ids.join(", ")}</TableCell>
        <TableCell className="whitespace-nowrap tabular-nums">
          {entry.ticket_number && (
            <Link to={`/desk/${entry.ticket_number}`} className="text-primary hover:underline">{entry.ticket_number}</Link>
          )}
        </TableCell>
        <TableCell>
          <button
            type="button"
            aria-expanded={open}
            aria-controls={open ? detailsId : undefined}
            aria-label={`Chi tiết bản ghi ${entry.id}`}
            onClick={onToggle}
            className="inline-flex size-6 items-center justify-center rounded-sm hover:bg-accent pointer-coarse:size-10"
          >
            <Chevron className="size-4" aria-hidden />
          </button>
        </TableCell>
      </TableRow>
      {open && <DetailsPanel entry={entry} id={detailsId} />}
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
  const [openIds, setOpenIds] = useState<ReadonlySet<number>>(new Set());
  const toggle = (id: number) =>
    setOpenIds((previous) => {
      const next = new Set(previous);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  return (
    <Table label="Nhật ký kiểm toán" busy={busy} className={DENSE_CELLS}>
      <thead>
        <tr>
          <SortableTableHead direction={order} onSort={onToggleOrder} numeric={false}>Thời điểm</SortableTableHead>
          <TableHead>Tác nhân</TableHead>
          <TableHead>Kênh</TableHead>
          <TableHead>Hành động</TableHead>
          <TableHead>Đối tượng</TableHead>
          <TableHead>Kết quả</TableHead>
          <TableHead>Quy tắc</TableHead>
          <TableHead>Ticket</TableHead>
          <TableHead><span className="sr-only">Chi tiết</span></TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((entry) => (
          <AuditRow key={entry.id} entry={entry} open={openIds.has(entry.id)} onToggle={() => toggle(entry.id)} />
        ))}
      </tbody>
    </Table>
  );
}
