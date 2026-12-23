import type { ComponentPropsWithRef, CSSProperties, ElementType } from "react";
import { cn } from "@/lib/utils";

/** Track widths in px; the thumb drawn inside is half as wide (index.css). */
const SIZES = { sm: 8, md: 12, lg: 16 } as const;
const OVERFLOW = { vertical: "overflow-y-auto", horizontal: "overflow-x-auto", both: "overflow-auto" } as const;

type ScrollAreaProps<T extends ElementType> = Omit<ComponentPropsWithRef<T>, "as" | "size" | "orientation"> & {
  as?: T;
  size?: keyof typeof SIZES | number;
  orientation?: keyof typeof OVERFLOW;
};

/**
 * The one way to make a part of a page scroll. Scrolling stays the browser's own, so the keyboard,
 * touch and screen readers work as usual; only the look of the bar is ours. Every other prop, `ref`
 * included, goes to the element named by `as`.
 */
export function ScrollArea<T extends ElementType = "div">({
  as,
  size = "md",
  orientation = "vertical",
  className,
  style,
  ...props
}: ScrollAreaProps<T>) {
  const Element: ElementType = as ?? "div";
  const track = typeof size === "number" ? size : SIZES[size];
  return (
    <Element
      data-scroll-area=""
      className={cn(OVERFLOW[orientation], className)}
      style={{ ...(style as CSSProperties | undefined), "--scrollbar-size": `${track}px` } as CSSProperties}
      {...props}
    />
  );
}
