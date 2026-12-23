import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex shrink-0 cursor-pointer items-center justify-center gap-1 rounded-md text-sm font-medium whitespace-nowrap disabled:cursor-not-allowed disabled:border disabled:border-border disabled:bg-muted disabled:text-muted-foreground aria-disabled:cursor-not-allowed aria-disabled:text-muted-foreground aria-disabled:hover:bg-transparent",
  {
    variants: {
      variant: {
        primary: "bg-primary text-primary-foreground hover:bg-primary-hover",
        outline: "border border-border bg-card text-foreground hover:bg-accent",
        ghost: "text-foreground hover:bg-accent",
        /** A destructive choice next to the primary one: said in red, without competing with it. */
        "destructive-outline": "border border-destructive bg-card text-destructive hover:bg-destructive-subtle",
        destructive: "bg-destructive text-destructive-foreground hover:bg-destructive-hover",
      },
      size: {
        default: "h-(--control-height) px-3 pointer-coarse:min-h-11",
        sm: "h-(--control-height-sm) px-2 text-cell pointer-coarse:min-h-11",
        icon: "size-(--control-height) pointer-coarse:size-11",
        "icon-sm": "size-(--control-height-sm) pointer-coarse:size-11",
        /** An action inside a table row or list entry: words only, on the line of the other cells. */
        row: "-mx-2 h-6 px-2 text-cell disabled:border-0 disabled:bg-transparent pointer-coarse:min-h-11",
      },
    },
    compoundVariants: [
      { variant: "ghost", size: "row", class: "hover:bg-selected" },
      {
        // Red only once pointed at or focused: a column of red words would shout on every row.
        variant: "destructive",
        size: "row",
        class: "bg-transparent text-foreground hover:bg-destructive-subtle hover:text-destructive focus-visible:text-destructive",
      },
    ],
    defaultVariants: { variant: "primary", size: "default" },
  },
);

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
  loading?: boolean;
}

export function Button({ className, variant, size, asChild, loading, type, disabled, children, ...props }: ButtonProps) {
  const classes = cn(buttonVariants({ variant, size }), className);
  if (asChild) {
    return (
      <Slot className={classes} {...props}>
        {children}
      </Slot>
    );
  }
  return (
    <button className={classes} type={type ?? "button"} disabled={disabled || loading} {...props}>
      {loading && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}
