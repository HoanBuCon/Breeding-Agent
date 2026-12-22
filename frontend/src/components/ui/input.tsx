import { ChevronDown } from "lucide-react";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

const field =
  "w-full rounded-md border border-input bg-card text-sm text-foreground placeholder:text-muted-foreground disabled:cursor-not-allowed disabled:bg-muted disabled:text-muted-foreground aria-invalid:border-destructive";
const singleLine = "h-(--control-height) pointer-coarse:min-h-11";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input className={cn(field, singleLine, "px-2", className)} {...props} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea className={cn(field, "px-2 py-1", className)} {...props} />;
}

/** A native select, so the keyboard and the phone behave as usual, with its own chevron. It is as wide
 * as its longest option unless the container stretches it; `className` sizes the whole control. */
export function Select({ className, ...props }: ComponentProps<"select">) {
  return (
    <span className={cn("relative inline-flex max-w-full min-w-0", className)}>
      <select className={cn(field, singleLine, "select-field")} {...props} />
      <ChevronDown className="pointer-events-none absolute top-1/2 right-2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
    </span>
  );
}
