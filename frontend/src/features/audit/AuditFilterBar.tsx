import { useId, useState, type RefObject } from "react";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { CHANNEL_LABEL } from "@/lib/format";
import { cn } from "@/lib/utils";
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
    <div className="relative flex items-center gap-2">
      <label htmlFor={fieldId}>{label}</label>
      <Input
        id={fieldId}
        className="w-32"
        value={draft}
        placeholder={placeholder}
        aria-invalid={invalid || undefined}
        aria-describedby={invalid ? hintId : undefined}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => event.key === "Enter" && commit()}
      />
      {invalid && (
        <span id={hintId} className="max-w-64 text-xs text-destructive">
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
  // Open from the start when the address already filters on one of them, so no filter in force is out of sight.
  const [more, setMore] = useState(() => Boolean(values.actor_type || values.actor || values.channel || values.rule || values.ticket || values.conversation));
  const moreId = useId();
  return (
    <>
      <label className="flex items-center gap-2">
        Từ ngày
        <Input ref={firstControl} type="date" className="w-36" value={values.from} max={values.to || undefined} onChange={(e) => onChange("from", e.target.value)} />
      </label>
      <label className="flex items-center gap-2">
        Đến ngày
        <Input type="date" className="w-36" value={values.to} min={values.from || undefined} onChange={(e) => onChange("to", e.target.value)} />
      </label>
      <label className="flex items-center gap-2">
        Nhóm hành động
        <Select className="w-48" value={values.action} onChange={(e) => onChange("action", e.target.value)}>
          <option value="">Tất cả</option>
          {Object.entries(ACTION_GROUPS).map(([prefix, label]) => (
            <option key={prefix} value={prefix}>{label}</option>
          ))}
        </Select>
      </label>
      <label className="flex items-center gap-2">
        Kết quả
        <Select value={values.outcome} onChange={(e) => onChange("outcome", e.target.value)}>
          <option value="">Tất cả</option>
          {OUTCOMES.map((value) => (
            <option key={value} value={value}>{outcomeLabel(value)}</option>
          ))}
        </Select>
      </label>
      <Button variant="ghost" size="sm" aria-expanded={more} aria-controls={moreId} onClick={() => setMore(!more)}>
        {more ? "Ẩn bớt bộ lọc" : "Thêm bộ lọc"}
      </Button>
      <div id={moreId} className={cn("w-full flex-wrap items-center gap-x-4 gap-y-2", more ? "flex" : "hidden")}>
        <label className="flex items-center gap-2">
          Loại tác nhân
          <Select value={values.actor_type} onChange={(e) => onChange("actor_type", e.target.value)}>
            <option value="">Tất cả</option>
            {ACTOR_TYPES.map((value) => (
              <option key={value} value={value}>{actorTypeLabel(value)}</option>
            ))}
          </Select>
        </label>
        <CodeField label="Mã nhân viên" value={values.actor} placeholder="NV0001" onCommit={(v) => onChange("actor", v)} />
        <label className="flex items-center gap-2">
          Kênh
          <Select value={values.channel} onChange={(e) => onChange("channel", e.target.value)}>
            <option value="">Tất cả</option>
            {Object.entries(CHANNEL_LABEL).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </Select>
        </label>
        <CodeField label="Mã quy tắc" value={values.rule} placeholder="BR-08" onCommit={(v) => onChange("rule", v)} />
        <CodeField label="Mã ticket" value={values.ticket} placeholder="INC-000123" onCommit={(v) => onChange("ticket", v)} />
        <CodeField label="Mã hội thoại" value={values.conversation} placeholder="mã công khai" onCommit={(v) => onChange("conversation", v)} />
      </div>
    </>
  );
}
