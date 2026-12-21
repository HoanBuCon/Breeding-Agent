import { useId, useState, type RefObject } from "react";
import { Input, Select } from "@/components/ui/input";
import { CHANNEL_LABEL } from "@/lib/format";
import { isCode, type FilterName, type FilterValues } from "./filters";
import { ACTION_GROUPS, actorTypeLabel, outcomeLabel } from "./labels";

const ACTOR_TYPES = ["agent", "employee", "system"];
const OUTCOMES = ["success", "denied", "error"];
const CODE_HINT = "Chỉ gồm chữ, số, dấu chấm, gạch ngang và gạch dưới.";

interface CodeFieldProps {
  label: string;
  value: string;
  placeholder: string;
  onCommit: (value: string) => void;
}

/** Applies on Enter or when the field loses focus, not on every key, so typing does not fire a request per letter. */
function CodeField({ label, value, placeholder, onCommit }: CodeFieldProps) {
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
        id={fieldId}
        className="w-36"
        value={draft}
        placeholder={placeholder}
        aria-invalid={invalid || undefined}
        aria-describedby={invalid ? hintId : undefined}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => event.key === "Enter" && commit()}
      />
      {invalid && (
        <span id={hintId} className="max-w-36 text-xs text-destructive">
          {CODE_HINT}
        </span>
      )}
    </div>
  );
}

interface AuditFilterBarProps {
  values: FilterValues;
  firstControl: RefObject<HTMLInputElement | null>;
  onChange: (name: FilterName, value: string) => void;
}

export function AuditFilterBar({ values, firstControl, onChange }: AuditFilterBarProps) {
  return (
    <div className="mb-3 flex shrink-0 flex-wrap items-start gap-x-4 gap-y-2">
      <label className="flex flex-col gap-1">
        Từ ngày
        <Input ref={firstControl} type="date" className="w-40" value={values.from} max={values.to || undefined} onChange={(e) => onChange("from", e.target.value)} />
      </label>
      <label className="flex flex-col gap-1">
        Đến ngày
        <Input type="date" className="w-40" value={values.to} min={values.from || undefined} onChange={(e) => onChange("to", e.target.value)} />
      </label>
      <label className="flex flex-col gap-1">
        Loại tác nhân
        <Select className="w-36" value={values.actor_type} onChange={(e) => onChange("actor_type", e.target.value)}>
          <option value="">Tất cả</option>
          {ACTOR_TYPES.map((value) => (
            <option key={value} value={value}>{actorTypeLabel(value)}</option>
          ))}
        </Select>
      </label>
      <CodeField label="Mã nhân viên" value={values.actor} placeholder="NV0001" onCommit={(v) => onChange("actor", v)} />
      <label className="flex flex-col gap-1">
        Kênh
        <Select className="w-40" value={values.channel} onChange={(e) => onChange("channel", e.target.value)}>
          <option value="">Tất cả</option>
          {Object.entries(CHANNEL_LABEL).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </Select>
      </label>
      <label className="flex flex-col gap-1">
        Nhóm hành động
        <Select className="w-48" value={values.action} onChange={(e) => onChange("action", e.target.value)}>
          <option value="">Tất cả</option>
          {Object.entries(ACTION_GROUPS).map(([prefix, label]) => (
            <option key={prefix} value={prefix}>{label}</option>
          ))}
        </Select>
      </label>
      <label className="flex flex-col gap-1">
        Kết quả
        <Select className="w-36" value={values.outcome} onChange={(e) => onChange("outcome", e.target.value)}>
          <option value="">Tất cả</option>
          {OUTCOMES.map((value) => (
            <option key={value} value={value}>{outcomeLabel(value)}</option>
          ))}
        </Select>
      </label>
      <CodeField label="Mã quy tắc" value={values.rule} placeholder="BR-08" onCommit={(v) => onChange("rule", v)} />
      <CodeField label="Mã ticket" value={values.ticket} placeholder="INC-000123" onCommit={(v) => onChange("ticket", v)} />
      <CodeField label="Mã hội thoại" value={values.conversation} placeholder="mã công khai" onCommit={(v) => onChange("conversation", v)} />
    </div>
  );
}
