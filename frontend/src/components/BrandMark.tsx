import { Link } from "react-router-dom";
import still from "@/assets/agent-67-still.png";
import animated from "@/assets/agent-67.gif";
import { APP_NAME } from "@/lib/pageTitle";
import { cn } from "@/lib/utils";

/** The product mark, an animated picture; still for people who ask for less motion. The favicon is the same file. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <picture className="contents">
      <source srcSet={still} media="(prefers-reduced-motion: reduce)" />
      <img src={animated} alt="" width={32} height={32} className={cn("size-8 shrink-0 rounded-md", className)} />
    </picture>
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
