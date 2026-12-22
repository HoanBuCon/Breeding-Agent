import { useId, useState, type RefObject } from "react";
import { Input } from "@/components/ui/input";
import { BLOCKED_ON, isCode, type FilterName, type FilterValues } from "./filters";

const CODE_HINT = "Chỉ gồm chữ, số, dấu chấm, gạch ngang và gạch dưới.";

interface CodeFieldProps {
  label: string;
  value: string;
  placeholder: string;
  inputRef?: RefObject<HTMLInputElement | null>;
  onCommit: (value: string) => void;
}

/** Applies on Enter or when the field loses focus, so typing does not fire a request per letter. */
function CodeField({ label, value, placeholder, inputRef, onCommit }: CodeFieldProps) {
  const fieldId = useId();
  const hintId = `${fieldId}-hint`;
  const [draft, setDraft] = useState(value);
  const [synced, setSynced] = useState(value);
  if (value !== synced) {
    setSynced(value);
    setDraft(value);
  }
  const text = draft.trim();
  const invalid = text !== "" && !isCode(text);
  const commit = () => {
    if (!invalid && text !== value) onCommit(text);
  };
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={fieldId}>{label}</label>
      <Input
        ref={inputRef}
        id={fieldId}
        className="w-40"
        value={draft}
        placeholder={placeholder}
        aria-invalid={invalid || undefined}
        aria-describedby={invalid ? hintId : undefined}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => event.key === "Enter" && commit()}
      />
      {invalid && (
        <span id={hintId} className="max-w-40 text-xs text-destructive">
          {CODE_HINT}
        </span>
      )}
    </div>
  );
}

interface TraceFilterBarProps {
  values: FilterValues;
  firstControl: RefObject<HTMLInputElement | null>;
  onChange: (name: FilterName, value: string) => void;
}

export function TraceFilterBar({ values, firstControl, onChange }: TraceFilterBarProps) {
  return (
    <div className="mb-3 flex shrink-0 flex-wrap items-start gap-x-4 gap-y-2">
      <CodeField inputRef={firstControl} label="Mã ticket" value={values.ticket} placeholder="INC-000123" onCommit={(v) => onChange("ticket", v)} />
      <CodeField label="Mã nhân viên" value={values.employee} placeholder="NV0001" onCommit={(v) => onChange("employee", v)} />
      <CodeField label="Mã hội thoại" value={values.conversation} placeholder="mã công khai" onCommit={(v) => onChange("conversation", v)} />
      <label className="flex h-full min-h-9 items-center gap-2 self-end">
        <input
          type="checkbox"
          className="size-4 accent-primary"
          checked={values.blocked === BLOCKED_ON}
          onChange={(event) => onChange("blocked", event.target.checked ? BLOCKED_ON : "")}
        />
        Chỉ hội thoại có lời gọi bị chặn
      </label>
    </div>
  );
}
