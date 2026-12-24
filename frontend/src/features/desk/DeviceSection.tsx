import { useState } from "react";
import type { DeskTicket } from "@/api/types";
import { FieldHeading } from "@/components/RecordLayout";
import { Button } from "@/components/ui/button";
import { useMe } from "@/features/auth/session";
import { ChangeDeviceDialog } from "./ChangeDeviceDialog";

const ENDED = ["resolved", "closed", "rejected", "cancelled"];

/** Offered for an open device ticket to an IT admin who is not its requester. A hint only: the server checks. */
export function DeviceSection({ ticket, onChanged }: { ticket: DeskTicket; onChanged: () => void }) {
  const me = useMe().data;
  const [open, setOpen] = useState(false);
  const offered =
    me?.role === "it_admin" &&
    ticket.category === "account" &&
    ticket.subcategory === "mfa_device" &&
    !ENDED.includes(ticket.status) &&
    !!ticket.requester_code &&
    ticket.requester_code !== me.employee_code;
  if (!offered) return null;
  return (
    <div>
      <FieldHeading>Thiết bị nhận mã xác minh</FieldHeading>
      <Button variant="secondary" onClick={() => setOpen(true)}>
        Đổi thiết bị
      </Button>
      {open && <ChangeDeviceDialog ticket={ticket} onClose={() => setOpen(false)} onChanged={onChanged} />}
    </div>
  );
}
