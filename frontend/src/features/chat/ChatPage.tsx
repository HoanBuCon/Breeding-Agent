import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquarePlus, MoreHorizontal, Pin } from "lucide-react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { ConversationListItem } from "@/api/types";
import { ParticleField } from "@/components/ParticleField";
import { ErrorState, InlineError, Loading } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { formatDateTime } from "@/lib/format";
import { NARROW_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { cn } from "@/lib/utils";
import { useMe } from "@/features/auth/session";
import { conversationPath, ROUTES } from "@/lib/routes";
import { ConversationMenu, conversationName, NEW_CONVERSATION_LABEL } from "./ConversationMenu";
import { ConversationView } from "./ConversationView";

/** A conversation nobody wrote in, named or pinned adds nothing to the list, except the one that is open. */
export function visibleConversations(items: readonly ConversationListItem[], openId: string | undefined) {
  return items.filter((item) => item.preview !== "" || item.title || item.pinned || item.public_id === openId);
}

export function ChatPage() {
  const { publicId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const me = useMe();
  const loggedIn = Boolean(me.data);
  // Chat is open to visitors, so it has no RequireUser; an account held to a password change is sent there.
  const mustChangePassword = me.data?.must_change_password === true;
  const narrow = useMediaQuery(NARROW_QUERY);

  const list = useQuery({
    queryKey: queryKeys.conversations,
    queryFn: api.listConversations,
    enabled: loggedIn && !mustChangePassword,
  });
  const open = useMutation({
    mutationFn: api.openConversation,
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversations });
      navigate(conversationPath(created.public_id));
    },
  });
  const conversations = visibleConversations(list.data ?? [], publicId);
  const current = conversations.find((item) => item.public_id === publicId);

  const newConversationButton = (
    <Button variant="secondary" size="sm" onClick={() => open.mutate()} loading={open.isPending}>
      <MessageSquarePlus className="size-4" aria-hidden /> {NEW_CONVERSATION_LABEL}
    </Button>
  );

  // Waiting for the account keeps the conversation from being asked for and refused first.
  if (me.isPending) return <Loading />;
  if (mustChangePassword) return <Navigate to={ROUTES.changePassword} replace />;

  return (
    <div className="flex h-(--page-height) flex-col md:flex-row">
      <h1 className="sr-only">Trò chuyện với trợ lý IT</h1>
      {loggedIn && narrow && (
        <div className="flex items-center gap-2 border-b border-border bg-chrome px-(--page-gutter) py-2">
          <label className="flex min-w-0 flex-1 items-center gap-2">
            <span className="sr-only">Hội thoại</span>
            <Select
              className="w-full"
              value={publicId ?? ""}
              onChange={(e) => e.target.value && navigate(conversationPath(e.target.value))}
            >
              <option value="">Chọn hội thoại cũ</option>
              {conversations.map((item) => (
                <option key={item.public_id} value={item.public_id}>
                  {conversationName(item).slice(0, 40)} - {formatDateTime(item.started_at)}
                </option>
              ))}
            </Select>
          </label>
          {current && (
            <ConversationMenu item={current}>
              <Button variant="ghost" size="icon-sm" aria-label={`Thao tác cho ${conversationName(current)}`}>
                <MoreHorizontal className="size-4" aria-hidden />
              </Button>
            </ConversationMenu>
          )}
          {newConversationButton}
        </div>
      )}
      {loggedIn && !narrow && (
        <aside className="flex w-64 shrink-0 flex-col border-r border-border bg-chrome">
          <div className="flex h-11 shrink-0 items-center justify-between gap-2 px-(--page-gutter)">
            <h2 className="text-sm font-semibold">Hội thoại</h2>
            {newConversationButton}
          </div>
          <ScrollArea as="nav" aria-label="Hội thoại của tôi" className="min-h-0 flex-1">
            {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
            {list.data && conversations.length === 0 && (
              <p className="p-4 text-center text-muted-foreground">Chưa có hội thoại nào.</p>
            )}
            <ul className="flex flex-col gap-1 pt-1 pb-2">
              {conversations.map((item) => (
                <li key={item.public_id} className="group relative">
                  <Link
                    to={conversationPath(item.public_id)}
                    className={cn(
                      "mx-2 block rounded-md py-1 pr-8 pl-[calc(var(--page-gutter)-0.5rem)] text-cell hover:bg-accent",
                      item.public_id === publicId && "bg-selected",
                    )}
                  >
                    <span className={cn("block truncate", !item.preview && !item.title && "text-muted-foreground")}>
                      {conversationName(item)}
                    </span>
                    <span className="flex items-center gap-1 text-xs text-muted-foreground tabular-nums">
                      {item.pinned && (
                        <>
                          <Pin className="size-3" aria-hidden />
                          <span className="sr-only">Đã ghim</span>
                        </>
                      )}
                      {formatDateTime(item.started_at)}
                    </span>
                  </Link>
                  {/* Shown when pointed at or reached by keyboard; always on a touch screen. */}
                  <ConversationMenu item={item}>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      className="invisible absolute top-1/2 right-3 -translate-y-1/2 group-focus-within:visible group-hover:visible data-[state=open]:visible pointer-coarse:visible"
                      aria-label={`Thao tác cho ${conversationName(item)}`}
                    >
                      <MoreHorizontal className="size-4" aria-hidden />
                    </Button>
                  </ConversationMenu>
                </li>
              ))}
            </ul>
          </ScrollArea>
        </aside>
      )}
      <section className="relative isolate min-h-0 min-w-0 flex-1" aria-label="Hội thoại">
        <ParticleField reading="column" />
        {publicId ? (
          <ConversationView key={publicId} publicId={publicId} loggedIn={loggedIn} item={current} />
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-3 p-4 text-center">
            <p className="max-w-prose text-muted-foreground">
              {loggedIn
                ? narrow
                  ? "Chọn một hội thoại cũ ở danh sách phía trên hoặc bắt đầu hội thoại mới."
                  : "Chọn một hội thoại ở bên trái hoặc bắt đầu hội thoại mới."
                : "Bạn đang chat chưa đăng nhập. Trợ lý chỉ hỗ trợ các việc không cần xác minh danh tính, hoặc xác minh bằng mã OTP."}
            </p>
            <Button onClick={() => open.mutate()} loading={open.isPending}>
              Bắt đầu hội thoại
            </Button>
            <InlineError error={open.error} />
            {!loggedIn && (
              <Link to={ROUTES.login} className="link">
                Đăng nhập
              </Link>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
