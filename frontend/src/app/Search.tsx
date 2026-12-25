import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { CheckSquare, KeyRound, LayoutList, MessageSquare, Search, ShieldCheck, Ticket, User } from "lucide-react";
import { useEffect, useId, useState, type KeyboardEvent, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { SearchResults, User as Me } from "@/api/types";
import { useNavItems, type NavItem } from "@/app/navItems";
import { ApprovalStatusBadge, StatusBadge } from "@/components/TicketBadges";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tooltip } from "@/components/ui/tooltip";
import { useMe, useSignInMethod } from "@/features/auth/session";
import { formatDateTime } from "@/lib/format";
import { SEARCH_MAX_CHARS } from "@/lib/limits";
import { approvalPath, conversationPath, deskTicketPath, ROUTES, ticketPath } from "@/lib/routes";
import { cleanSearchText, foldText } from "@/lib/search";
import { cn } from "@/lib/utils";

const OPEN_LABEL = "Tìm kiếm";
const MIN_CHARS = 2; // the server refuses less
const TYPING_PAUSE_MS = 250;

interface Entry {
  to: string;
  icon: ReactNode;
  title: string;
  detail?: ReactNode;
}
interface Group {
  name: string;
  entries: Entry[];
}

function useSettled(value: string): string {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), TYPING_PAUSE_MS);
    return () => window.clearTimeout(timer);
  }, [value]);
  return settled;
}

const icon = (Icon: typeof Search) => <Icon className="size-4" aria-hidden />;

function pageGroup(items: readonly NavItem[], external: boolean, text: string): Group {
  const pages: Entry[] = items.map((item) => ({ to: item.to, icon: icon(item.icon), title: item.label }));
  pages.push({ to: ROUTES.access, icon: icon(ShieldCheck), title: "Quyền của tôi" });
  if (!external) pages.push({ to: ROUTES.changePassword, icon: icon(KeyRound), title: "Đổi mật khẩu" });
  const wanted = foldText(text);
  return { name: "Trang", entries: pages.filter((page) => foldText(page.title).includes(wanted)) };
}

function foundGroups(found: SearchResults, me: Me): Group[] {
  const toTicket = me.is_it_staff ? deskTicketPath : ticketPath;
  return [
    {
      name: "Ticket",
      entries: found.tickets.map((ticket) => ({
        to: toTicket(ticket.number),
        icon: icon(Ticket),
        title: ticket.subject,
        detail: (
          <>
            <span className="tabular-nums">{ticket.number}</span> <StatusBadge status={ticket.status} />
          </>
        ),
      })),
    },
    {
      name: "Hội thoại",
      entries: found.conversations.map((item) => ({
        to: conversationPath(item.public_id),
        icon: icon(MessageSquare),
        title: item.title || item.preview,
        detail: (
          <>
            <span className="shrink-0 tabular-nums">{formatDateTime(item.started_at)}</span>
            {item.excerpt && item.excerpt !== item.preview && <span className="truncate">{item.excerpt}</span>}
          </>
        ),
      })),
    },
    {
      name: "Phê duyệt",
      entries: found.approvals.map((item) => ({
        to: approvalPath(item.approval_number),
        icon: icon(CheckSquare),
        title: item.ticket_subject,
        detail: (
          <>
            <span className="tabular-nums">{item.approval_number}</span>
            <span className="truncate">{item.requester_name}</span>
            <ApprovalStatusBadge status={item.status} />
          </>
        ),
      })),
    },
    {
      name: "Nhân sự",
      entries: found.people.map((person) => ({
        to: `${ROUTES.people}?q=${encodeURIComponent(person.employee_code)}`,
        icon: icon(User),
        title: person.full_name,
        detail: (
          <>
            <span className="tabular-nums">{person.employee_code}</span>
            <span className="truncate">{person.department_name}</span>
          </>
        ),
      })),
    },
  ];
}

/** On the queue the search is one more filter beside those in force; from elsewhere it opens the queue. */
function useQueueSearch(text: string): Entry {
  const { pathname, search } = useLocation();
  const params = new URLSearchParams(pathname === ROUTES.desk ? search : "");
  params.set("q", text);
  params.delete("page");
  return { to: `${ROUTES.desk}?${params}`, icon: icon(LayoutList), title: `Lọc hàng đợi theo "${text}"` };
}

/**
 * A combobox: the focus stays in the box, the arrows move through the results and Enter opens the one
 * that is marked: the one chosen by arrow or pointer, else the top one once something is typed.
 */
function SearchPanel({ me, onDone }: { me: Me; onDone: () => void }) {
  const [draft, setDraft] = useState("");
  const [marked, setMarked] = useState<number | null>(null);
  const navigate = useNavigate();
  const listId = useId();
  const { external } = useSignInMethod();
  const items = useNavItems();
  const text = cleanSearchText(draft);
  const settled = useSettled(text);
  const inQueue = useQueueSearch(text);
  const asked = text.length >= MIN_CHARS;
  const found = useQuery({
    queryKey: queryKeys.search(settled),
    queryFn: () => api.search(settled),
    enabled: asked && settled.length >= MIN_CHARS,
    placeholderData: keepPreviousData,
  });

  const groups = [
    { name: "Hàng đợi", entries: me.is_it_staff && text ? [inQueue] : [] },
    ...(asked && found.data ? foundGroups(found.data, me) : []),
    pageGroup(items, external, text),
  ].filter((group) => group.entries.length > 0);
  const entries = groups.flatMap((group) => group.entries);
  const current = Math.min(marked ?? (text ? 0 : -1), entries.length - 1);
  const searching = asked && (settled !== text || found.isFetching);

  const open = (entry: Entry | undefined) => {
    if (!entry) return;
    onDone();
    navigate(entry.to);
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.nativeEvent.isComposing) return;
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step && entries.length > 0) {
      event.preventDefault();
      const next = current < 0 && step < 0 ? entries.length - 1 : (current + step + entries.length) % entries.length;
      setMarked(next);
      document.getElementById(`${listId}-${next}`)?.scrollIntoView?.({ block: "nearest" });
    } else if (event.key === "Enter") {
      event.preventDefault();
      open(entries[current]);
    }
  };
  const status = found.isError
    ? "Không tìm được, hãy thử lại."
    : searching
      ? "Đang tìm..."
      : entries.length === 0
        ? "Không có kết quả."
        : "";

  let position = -1;
  return (
    <>
      <div className="relative">
        <Search className="absolute top-1/2 left-2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
        <Input
          type="search"
          role="combobox"
          aria-label="Từ khóa"
          aria-expanded
          aria-controls={listId}
          aria-activedescendant={current >= 0 ? `${listId}-${current}` : undefined}
          placeholder="Mã, tiêu đề, nội dung đã nhắn, tên trang"
          className="w-full pl-8"
          autoComplete="off"
          maxLength={SEARCH_MAX_CHARS}
          autoFocus
          value={draft}
          onChange={(event) => {
            setDraft(event.target.value);
            setMarked(null);
          }}
          onKeyDown={onKeyDown}
        />
      </div>
      <p role="status" className={cn("text-cell text-muted-foreground", !status && "sr-only")}>
        {status}
      </p>
      <ScrollArea
        id={listId}
        role="listbox"
        aria-label="Kết quả"
        size="sm"
        className="-mx-2 max-h-[60dvh]"
        onPointerLeave={() => setMarked(null)}
      >
        {groups.map((group) => (
          <div key={group.name} role="group" aria-label={group.name}>
            <p className="px-2 pt-2 pb-1 text-xs font-medium text-muted-foreground" aria-hidden>
              {group.name}
            </p>
            {group.entries.map((entry) => {
              const index = (position += 1);
              return (
                <div
                  key={entry.to}
                  id={`${listId}-${index}`}
                  role="option"
                  aria-selected={index === current}
                  onPointerMove={() => setMarked(index)}
                  onClick={() => open(entry)}
                  className={cn(
                    "flex cursor-pointer items-start gap-2 rounded-md px-2 py-1 pointer-coarse:py-2",
                    index === current && "bg-secondary",
                  )}
                >
                  <span className="mt-0.5 text-muted-foreground">{entry.icon}</span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate">{entry.title}</span>
                    {entry.detail && (
                      <span className="flex items-center gap-2 text-xs text-muted-foreground">{entry.detail}</span>
                    )}
                  </span>
                </div>
              );
            })}
          </div>
        ))}
      </ScrollArea>
    </>
  );
}

/** The one search of the portal (UI_DESIGN 4), opened by its button or Ctrl+K. */
export function SearchDialog({ className }: { className?: string }) {
  const me = useMe().data;
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key.toLowerCase() !== "k" || !(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey)
        return;
      event.preventDefault();
      // Another dialog may hold unsaved input.
      if (!document.querySelector('[role="dialog"]')) setOpen(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  if (!me) return null;
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Tooltip content={`${OPEN_LABEL} (Ctrl+K)`} side="bottom">
        <DialogTrigger asChild>
          <Button variant="ghost" size="icon" className={className} aria-label={OPEN_LABEL}>
            <Search className="size-4" aria-hidden />
          </Button>
        </DialogTrigger>
      </Tooltip>
      {/* Held at the top, so the box does not move as results come and go. */}
      <DialogContent aria-describedby={undefined} className="top-[10dvh] max-w-xl translate-y-0">
        <DialogTitle className="sr-only">{OPEN_LABEL}</DialogTitle>
        <SearchPanel me={me} onDone={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  );
}
