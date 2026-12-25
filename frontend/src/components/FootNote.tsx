import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/** A line of small print under a form or an input box. All of them are centred under it (UI_DESIGN 8). */
export function FootNote({ className, ...props }: ComponentProps<"p">) {
  return <p className={cn("text-center text-xs text-muted-foreground", className)} {...props} />;
}
