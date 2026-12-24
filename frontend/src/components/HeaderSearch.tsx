import { Search, X } from "lucide-react";
import { useState, type FormEvent, type KeyboardEvent } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tooltip } from "@/components/ui/tooltip";
import { SEARCH_MAX_CHARS } from "@/lib/limits";
import { ROUTES } from "@/lib/routes";
import { cleanSearchText } from "@/lib/search";
import { useFilterUpdate } from "@/lib/useSearchParam";

interface HeaderSearchProps {
  narrow: boolean;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/**
 * The one search box for tickets, on the header of the IT portal (UI_DESIGN 4). On the queue it changes
 * `q` and keeps the other filters; anywhere else it opens the queue with that search. It shows the
 * search in force while the queue is open, so the queue page needs no box of its own.
 *
 * On a phone (`narrow`) it is a button until opened; the frame then gives the box the whole header.
 */
export function HeaderSearch({ narrow, open, onOpenChange }: HeaderSearchProps) {
  const { pathname } = useLocation();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const changeFilter = useFilterUpdate();
  const onQueue = pathname === ROUTES.desk;
  const applied = onQueue ? cleanSearchText(params.get("q") ?? "") : "";
  const [draft, setDraft] = useState(applied);
  const [syncedApplied, setSyncedApplied] = useState(applied);
  const [wasClosed, setWasClosed] = useState(false);
  if (applied !== syncedApplied) {
    // The address changed from outside (a chip removed, back, forward): the box follows it.
    setSyncedApplied(applied);
    setDraft(applied);
  }

  const close = () => {
    setWasClosed(true);
    onOpenChange(false);
  };
  const closeOnEscape = (event: KeyboardEvent) => {
    if (!narrow || event.key !== "Escape" || event.nativeEvent.isComposing) return;
    event.preventDefault(); // or the search field empties itself first
    close();
  };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = cleanSearchText(draft);
    if (onQueue) {
      changeFilter({ q: text });
      if (narrow) close();
    } else navigate(text ? `${ROUTES.desk}?q=${encodeURIComponent(text)}` : ROUTES.desk);
  };

  if (narrow && !open) {
    return (
      <Tooltip content="Tìm ticket" side="bottom">
        <Button
          variant="ghost"
          size="icon"
          className="-mr-1 ml-auto"
          aria-label="Tìm ticket"
          aria-expanded={false}
          autoFocus={wasClosed}
          onClick={() => onOpenChange(true)}
        >
          <Search className="size-4" aria-hidden />
        </Button>
      </Tooltip>
    );
  }

  return (
    <form
      role="search"
      aria-label="Tìm ticket"
      className="flex min-w-0 flex-1 items-center gap-1 sm:max-w-md"
      onSubmit={submit}
      onKeyDown={closeOnEscape}
    >
      <div className="relative min-w-0 flex-1">
        <Tooltip content="Tìm" side="bottom">
          <button
            type="submit"
            aria-label="Tìm"
            className="absolute top-1/2 left-0.5 inline-flex size-7 pointer-coarse:h-11 -translate-y-1/2 cursor-pointer items-center justify-center rounded-sm text-muted-foreground hover:text-foreground"
          >
            <Search className="size-4" aria-hidden />
          </button>
        </Tooltip>
        <Input
          name="q"
          type="search"
          aria-label="Tìm theo mã hoặc tiêu đề"
          placeholder="Tìm mã, tiêu đề"
          className="w-full pl-8"
          maxLength={SEARCH_MAX_CHARS}
          autoFocus={narrow}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
      </div>
      {narrow && (
        <Tooltip content="Đóng tìm kiếm" side="bottom">
          <Button variant="ghost" size="icon" aria-label="Đóng tìm kiếm" onClick={close}>
            <X className="size-4" aria-hidden />
          </Button>
        </Tooltip>
      )}
    </form>
  );
}
