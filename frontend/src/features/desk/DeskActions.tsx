import type { UseMutationResult } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import type { DeskTicket, TicketAction } from "@/api/types";
import { PANEL_SECTION } from "@/components/RecordLayout";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { useMe } from "@/features/auth/session";
import { ENDED_STATUSES } from "@/lib/ticketStatus";
import { AssignForm } from "./AssignForm";
import { DuplicateForm } from "./DuplicateForm";
import { GroupForm } from "./GroupForm";
import { StatusForm } from "./StatusForm";
import { TriageForm } from "./TriageForm";
import { canAssign } from "./assignRules";

interface DeskActionsProps {
  ticket: DeskTicket;
  /** Shared with the primary action of the header, so both show one state. */
  claim: UseMutationResult<TicketAction, Error, void>;
  onDone: () => void;
  /** The read-only properties, shown between the everyday actions and the rare ones. */
  properties: ReactNode;
}

/**
 * The side panel of a ticket, in the order IT uses it: the next move, who holds the ticket, what the
 * ticket is, then the rare moves folded away. Each section is a form, so Enter submits; a button is
 * blocked only while its request runs.
 */
export function DeskActions({ ticket, claim, onDone, properties }: DeskActionsProps) {
  const number = ticket.number;
  const me = useMe().data;
  const finished = ENDED_STATUSES.includes(ticket.status);

  return (
    <>
      <h2 className="sr-only">Thao tác</h2>
      {ticket.status === "new" && <TriageForm ticket={ticket} onDone={onDone} />}
      <StatusForm ticket={ticket} onDone={onDone} />

      {finished ? (
        <p className={`${PANEL_SECTION} text-muted-foreground`}>
          Ticket đã kết thúc nên không nhận hay đổi trạng thái được nữa; vẫn thêm được ghi chú nội bộ.
        </p>
      ) : (
        <section aria-labelledby="claim-heading" className={PANEL_SECTION}>
          <div className="flex min-h-7 flex-wrap items-center justify-between gap-2">
            <h3 id="claim-heading" className="text-cell font-semibold">
              Người xử lý
            </h3>
            {ticket.assignee_code === null && (
              <Button variant="secondary" size="sm" loading={claim.isPending} onClick={() => claim.mutate()}>
                Nhận ticket này
              </Button>
            )}
          </div>
          <InlineError error={claim.error} />
          {me && <AssignForm ticket={ticket} me={me} onDone={onDone} />}
        </section>
      )}

      <section className={PANEL_SECTION} aria-label="Thuộc tính">
        {properties}
      </section>
      {!finished && ticket.status !== "resolved" && me && canAssign(ticket, me) && (
        <Disclosure title="Chuyển nhóm xử lý">
          <GroupForm ticket={ticket} onDone={onDone} />
        </Disclosure>
      )}

      {ticket.next_statuses.includes("cancelled") && ticket.duplicate_numbers.length === 0 && (
        <Disclosure title="Đánh dấu trùng">
          <DuplicateForm number={number} onDone={onDone} />
        </Disclosure>
      )}
    </>
  );
}

function Disclosure({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="group border-b border-border last:border-b-0">
      <summary className="flex min-h-8 cursor-pointer items-center justify-between gap-2 px-(--page-gutter) text-cell font-medium hover:bg-accent pointer-coarse:min-h-11">
        {title}
        <ChevronRight className="size-4 shrink-0 text-muted-foreground group-open:rotate-90" aria-hidden />
      </summary>
      <div className="px-(--page-gutter) pt-1 pb-3">{children}</div>
    </details>
  );
}
