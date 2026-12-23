import { useId, type ReactNode } from "react";

export interface ControlProps {
  id: string;
  "aria-invalid": true | undefined;
  "aria-describedby": string | undefined;
}

interface FormFieldProps {
  label: string;
  error?: string | null;
  /** Read after the label and before the error, so a screen reader hears the rule and then what broke it. */
  help?: string;
  /** Most fields are required, so only the exception is marked (UI_DESIGN 5.4). */
  optional?: boolean;
  /** The label is read but not shown, where the heading or the button next to the field already says it. */
  hideLabel?: boolean;
  children: (control: ControlProps) => ReactNode;
}

export function FormField({ label, error, help, optional, hideLabel, children }: FormFieldProps) {
  const id = useId();
  const helpId = `${id}-help`;
  const errorId = `${id}-error`;
  const describedBy = [help && helpId, error && errorId].filter(Boolean).join(" ") || undefined;
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className={hideLabel ? "sr-only" : "font-medium"}>
        {label}
        {optional && <span className="font-normal text-muted-foreground"> (tùy chọn)</span>}
      </label>
      {help && (
        <p id={helpId} className="text-muted-foreground">
          {help}
        </p>
      )}
      {children({ id, "aria-invalid": error ? true : undefined, "aria-describedby": describedBy })}
      {error && (
        <p id={errorId} role="alert" className="text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
