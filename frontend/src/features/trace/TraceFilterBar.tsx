import type { RefObject } from "react";
import { CodeField } from "@/components/CodeField";
import { Checkbox } from "@/components/ui/input";
import { BLOCKED_ON, type FilterName, type FilterValues } from "./filters";

interface TraceFilterBarProps {
  values: FilterValues;
  firstControl: RefObject<HTMLInputElement | null>;
  onChange: (name: FilterName, value: string) => void;
}

export function TraceFilterBar({ values, firstControl, onChange }: TraceFilterBarProps) {
  return (
    <>
      <CodeField
        inputRef={firstControl}
        label="Mã ticket"
        value={values.ticket}
        placeholder="INC-000123"
        onCommit={(v) => onChange("ticket", v)}
      />
      <CodeField
        label="Mã nhân viên"
        value={values.employee}
        placeholder="NV0001"
        onCommit={(v) => onChange("employee", v)}
      />
      <CodeField
        label="Mã hội thoại"
        value={values.conversation}
        placeholder="mã công khai"
        onCommit={(v) => onChange("conversation", v)}
      />
      <label className="flex min-h-(--control-height) items-center gap-2 pointer-coarse:min-h-11">
        <Checkbox
          checked={values.blocked === BLOCKED_ON}
          onChange={(event) => onChange("blocked", event.target.checked ? BLOCKED_ON : "")}
        />
        Chỉ hội thoại có lời gọi bị chặn
      </label>
    </>
  );
}
