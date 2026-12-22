import { cn } from "@/lib/utils";

/** The product mark: "67" drawn as strokes, so it looks the same without the font. `public/favicon.svg` repeats these paths. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={cn("size-6 shrink-0", className)} aria-hidden focusable="false">
      <rect width="24" height="24" rx="4" className="fill-brand-muted" />
      <g fill="none" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="stroke-shell">
        <path d="M10.5 6.5C7.5 7.75 6 10.5 6 14.25" />
        <circle cx="8.75" cy="14.5" r="2.75" />
        <path d="M13 7h5.5l-3.5 10.5" />
      </g>
    </svg>
  );
}
