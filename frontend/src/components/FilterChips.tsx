import { X } from "lucide-react";
import { useRef, type RefObject } from "react";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

export interface FilterChip {
  /** The name of the filter in the address, such as "status". */
  id: string;
  /** Shown on the chip, such as "Trạng thái: Đang xử lý". */
  label: string;
}

interface FilterChipsProps {
  chips: readonly FilterChip[];
  onRemove: (id: string) => void;
  onClear: () => void;
  /** Where focus goes when the last chip is gone; its own button disappears with it. */
  fallbackFocus: RefObject<HTMLElement | null>;
  /** The empty-result block already has a clear button; two of them would only repeat each other. */
  hideClearAll?: boolean;
  className?: string;
}

/** The filters in force, each with its own remove button, and one button to drop them all. */
export function FilterChips({ chips, onRemove, onClear, fallbackFocus, hideClearAll, className }: FilterChipsProps) {
  const list = useRef<HTMLUListElement>(null);
  if (chips.length === 0) return null;

  const remove = (index: number, id: string) => {
    // Focus moves to a chip that stays before the one pressed disappears, or the keyboard user is thrown back to the page start.
    const buttons = Array.from(list.current?.querySelectorAll<HTMLButtonElement>("button") ?? []);
    const neighbour = buttons[index + 1] ?? buttons[index - 1];
    (neighbour ?? fallbackFocus.current)?.focus();
    onRemove(id);
  };
  const clearAll = () => {
    fallbackFocus.current?.focus();
    onClear();
  };

  return (
    <div className={cn("flex shrink-0 flex-wrap items-center gap-2", className)}>
      <ul ref={list} aria-label="Bộ lọc đang áp dụng" className="flex flex-wrap items-center gap-2">
        {chips.map((chip, index) => (
          <li key={chip.id} className="flex items-center gap-1 rounded-sm border border-border-strong bg-muted py-0.5 pr-0.5 pl-2 text-xs">
            {chip.label}
            <Tooltip content="Bỏ điều kiện này">
              <button
                type="button"
                aria-label={`Xóa bộ lọc ${chip.label}`}
                className="inline-flex size-5 cursor-pointer items-center justify-center rounded-sm hover:bg-selected pointer-coarse:size-8"
                onClick={() => remove(index, chip.id)}
              >
                <X className="size-4" aria-hidden />
              </button>
            </Tooltip>
          </li>
        ))}
      </ul>
      {!hideClearAll && (
        <Button variant="ghost" size="sm" onClick={clearAll}>
          Xóa bộ lọc
        </Button>
      )}
    </div>
  );
}
