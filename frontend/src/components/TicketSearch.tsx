import { Search, X } from "lucide-react";
import { useState, type FormEvent, type KeyboardEvent } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Tooltip } from "@/components/ui/tooltip";
import { SEARCH_MAX_CHARS } from "@/lib/limits";
import { ROUTES } from "@/lib/routes";
import { cleanSearchText } from "@/lib/search";
import { useFilterUpdate } from "@/lib/useSearchParam";
import { cn } from "@/lib/utils";

const OPEN_LABEL = "Tìm ticket";

/**
 * The one search for tickets of the IT portal (UI_DESIGN 4). On the queue it changes `q` and keeps the
 * other filters; anywhere else it opens the queue with that search. It starts from the search in force.
 */
function SearchForm({ onDone }: { onDone: () => void }) {
  const { pathname } = useLocation();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const changeFilter = useFilterUpdate();
  const onQueue = pathname === ROUTES.desk;
  const [draft, setDraft] = useState(onQueue ? cleanSearchText(params.get("q") ?? "") : "");

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = cleanSearchText(draft);
    onDone();
    if (onQueue) changeFilter({ q: text });
    else navigate(text ? `${ROUTES.desk}?q=${encodeURIComponent(text)}` : ROUTES.desk);
  };

  return (
    <form role="search" aria-label={OPEN_LABEL} className="relative min-w-0 flex-1" onSubmit={submit}>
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
        autoFocus
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
      />
    </form>
  );
}

/** In the sidebar: a button that opens the search over the page. */
export function SearchDialog({ className }: { className?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Tooltip content={OPEN_LABEL} side="right">
        <DialogTrigger asChild>
          <Button variant="ghost" size="icon" className={className} aria-label={OPEN_LABEL}>
            <Search className="size-4" aria-hidden />
          </Button>
        </DialogTrigger>
      </Tooltip>
      <DialogContent aria-describedby={undefined}>
        <DialogTitle>{OPEN_LABEL}</DialogTitle>
        <SearchForm onDone={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  );
}

/** On a phone: a button until opened; the frame then gives the box the whole header. */
export function HeaderSearch({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const [wasClosed, setWasClosed] = useState(false);
  const close = () => {
    setWasClosed(true);
    onOpenChange(false);
  };
  const closeOnEscape = (event: KeyboardEvent) => {
    if (event.key !== "Escape" || event.nativeEvent.isComposing) return;
    event.preventDefault(); // or the search field empties itself first
    close();
  };
  const label = open ? "Đóng tìm kiếm" : OPEN_LABEL;
  const Icon = open ? X : Search;
  return (
    <div className={cn("flex items-center gap-1", open ? "min-w-0 flex-1" : "-mr-1 ml-auto")} onKeyDown={closeOnEscape}>
      {open && <SearchForm onDone={close} />}
      <Tooltip key={label} content={label} side="bottom">
        <Button
          variant="ghost"
          size="icon"
          aria-label={label}
          aria-expanded={open}
          autoFocus={!open && wasClosed}
          onClick={open ? close : () => onOpenChange(true)}
        >
          <Icon className="size-4" aria-hidden />
        </Button>
      </Tooltip>
    </div>
  );
}
