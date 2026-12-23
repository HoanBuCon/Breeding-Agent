import { SlidersHorizontal } from "lucide-react";
import { useId, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** The filters of a list: in a row on a wide screen, behind one button on a phone. */
export function FilterPanel({
  active,
  children,
}: {
  /** How many filters are in force. */ active: number;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div className="flex flex-col items-start gap-2">
      <Button
        variant="secondary"
        size="sm"
        className="md:hidden"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        <SlidersHorizontal className="size-4" aria-hidden /> Bộ lọc{active > 0 && ` (${active})`}
      </Button>
      <div
        id={id}
        className={cn("w-full flex-wrap items-center gap-x-4 gap-y-2 text-cell md:flex", open ? "flex" : "hidden")}
      >
        {children}
      </div>
    </div>
  );
}
