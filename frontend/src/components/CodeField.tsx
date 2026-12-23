import { useId, useState, type RefObject } from "react";
import { Input } from "@/components/ui/input";
import { isCode } from "@/lib/limits";
import { cn } from "@/lib/utils";

const CODE_HINT = "Chỉ gồm chữ, số, dấu chấm, gạch ngang và gạch dưới.";

interface CodeFieldProps {
  label: string;
  /** The code in force. */
  value: string;
  placeholder: string;
  inputRef?: RefObject<HTMLInputElement | null>;
  /** Of the input. */
  className?: string;
  onCommit: (value: string) => void;
}

/** A filter by code. It applies on Enter or when the field loses focus, so typing does not fire a request per letter. */
export function CodeField({ label, value, placeholder, inputRef, className, onCommit }: CodeFieldProps) {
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
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor={fieldId}>{label}</label>
      <Input
        ref={inputRef}
        id={fieldId}
        className={cn("w-40", className)}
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
