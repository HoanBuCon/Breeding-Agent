import type { KeyboardEvent } from "react";
import { cn } from "@/lib/utils";

export interface TabItem<Id extends string> {
  id: Id;
  label: string;
}

interface TabListProps<Id extends string> {
  /** Accessible name of the row of tabs. */
  label: string;
  /** Starts the ids that tie each tab to the panel, `${prefix}-panel`, which the page renders. */
  prefix: string;
  tabs: readonly TabItem<Id>[];
  active: Id;
  onChange: (tab: Id) => void;
}

/** The views of one list as a row of tabs; arrows, Home and End move between them. */
export function TabList<Id extends string>({ label, prefix, tabs, active, onChange }: TabListProps<Id>) {
  const move = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const target = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1 }[event.key];
    if (target === undefined) return;
    event.preventDefault();
    const next = tabs[(target + tabs.length) % tabs.length]!;
    onChange(next.id);
    document.getElementById(`${prefix}-tab-${next.id}`)?.focus();
  };
  return (
    <div
      role="tablist"
      aria-label={label}
      className="flex shrink-0 flex-wrap gap-x-4 border-b border-border px-(--page-gutter)"
    >
      {tabs.map((tab, index) => {
        const selected = tab.id === active;
        return (
          <button
            key={tab.id}
            id={`${prefix}-tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={`${prefix}-panel`}
            tabIndex={selected ? 0 : -1}
            className={cn(
              "-mb-px h-8 border-b-2 whitespace-nowrap tabular-nums pointer-coarse:min-h-11",
              selected
                ? "border-primary font-medium text-foreground"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
            onClick={() => onChange(tab.id)}
            onKeyDown={(event) => move(event, index)}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}
