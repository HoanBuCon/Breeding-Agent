import { cva, type VariantProps } from "class-variance-authority";
import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex h-5 items-center gap-1 rounded-sm border px-1.5 text-xs font-medium whitespace-nowrap",
  {
    variants: {
      tone: {
        neutral: "border-transparent bg-muted text-secondary-foreground",
        info: "border-transparent bg-info-subtle text-info",
        success: "border-transparent bg-success-subtle text-success",
        warning: "border-transparent bg-warning-subtle text-warning",
        danger: "border-transparent bg-destructive-subtle text-destructive",
      },
      emphasis: { normal: "", strong: "border-info" },
    },
    defaultVariants: { tone: "neutral", emphasis: "normal" },
  },
);

export type BadgeTone = NonNullable<VariantProps<typeof badgeVariants>["tone"]>;

interface BadgeProps extends HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {
  icon?: ReactNode;
}

export function Badge({ className, tone, emphasis, icon, children, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ tone, emphasis }), className)} {...props}>
      {icon}
      {children}
    </span>
  );
}
