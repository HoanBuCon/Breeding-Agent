import { Link } from "react-router-dom";
import { APP_NAME } from "@/lib/pageTitle";
import { cn } from "@/lib/utils";

/** The product mark: "67" drawn as strokes, so it looks the same without the font. `public/favicon.svg` repeats these paths. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={cn("size-6 shrink-0", className)} aria-hidden focusable="false">
      <rect width="24" height="24" rx="4" className="fill-brand" />
      <g fill="none" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="stroke-brand-foreground">
        <path d="M10.5 6.5C7.5 7.75 6 10.5 6 14.25" />
        <circle cx="8.75" cy="14.5" r="2.75" />
        <path d="M13 7h5.5l-3.5 10.5" />
      </g>
    </svg>
  );
}

/** The mark and the name, leading home. `nameHidden` keeps the name for screen readers only. */
export function HomeLink({ nameHidden, className }: { nameHidden?: boolean; className?: string }) {
  return (
    <Link
      to="/"
      className={cn(
        "flex h-8 shrink-0 items-center gap-2 rounded-md px-1 font-semibold pointer-coarse:h-11 pointer-coarse:min-w-11 pointer-coarse:justify-center",
        className,
      )}
    >
      <BrandMark />
      <span className={cn(nameHidden && "sr-only")}>{APP_NAME}</span>
    </Link>
  );
}
