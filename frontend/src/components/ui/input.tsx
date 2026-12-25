import { ChevronDown } from "lucide-react";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

const field =
  "w-full rounded-md border border-field-line bg-field text-sm text-foreground placeholder:text-muted-foreground hover:bg-field-hover disabled:cursor-not-allowed disabled:bg-muted disabled:text-muted-foreground aria-invalid:border-destructive";
/** A surface that holds a text area and its buttons, and shows the focus of the text area as its own. */
export const COMPOSER = "composer flex flex-col rounded-lg border border-field-line bg-field";
/** A form of its own right above a composer: the same surface, with fields that stand out from it. */
export const COMPOSER_COMPANION =
  "flex flex-col gap-2 rounded-lg bg-muted px-4 py-3 [--field-focus:var(--background)] [--field:var(--background)]";
/** Grows with what is written, up to about ten lines; then it scrolls. */
export const COMPOSER_TEXT =
  "field-sizing-content min-h-14 max-h-56 resize-none border-0 bg-transparent px-4 outline-none hover:bg-transparent";
const singleLine = "h-(--control-height) pointer-coarse:min-h-11";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input className={cn(field, singleLine, "px-2", className)} {...props} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea className={cn(field, "px-2 py-1", className)} {...props} />;
}

export function Checkbox({ className, ...props }: Omit<ComponentProps<"input">, "type">) {
  return <input type="checkbox" className={cn("checkbox-field", className)} {...props} />;
}

/** A native select, so the keyboard and the phone behave as usual, with its own chevron. It is as wide
 * as its longest option unless the container stretches it; `className` sizes the whole control. */
export function Select({ className, ...props }: ComponentProps<"select">) {
  return (
    <span className={cn("relative inline-flex max-w-full min-w-0", className)}>
      <select className={cn(field, singleLine, "select-field")} {...props} />
      <ChevronDown
        className="pointer-events-none absolute top-1/2 right-2 size-4 -translate-y-1/2 text-muted-foreground"
        aria-hidden
      />
    </span>
  );
}
