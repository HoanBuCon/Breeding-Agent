import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquarePlus } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { Empty, ErrorBox, InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useMe } from "@/features/auth/session";
import { ConversationView } from "./ConversationView";

export function ChatPage() {
  const { publicId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const loggedIn = Boolean(useMe().data);

  const list = useQuery({
    queryKey: ["conversations"],
    queryFn: api.listConversations,
    enabled: loggedIn,
  });
  const open = useMutation({
    mutationFn: api.openConversation,
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
      navigate(`/chat/${created.public_id}`);
    },
  });

  return (
    <div className="mx-auto flex h-[calc(100vh-3.5rem)] max-w-6xl gap-4 p-4">
      {loggedIn && (
        <aside className="hidden w-64 shrink-0 flex-col rounded-md border border-border bg-card md:flex">
          <div className="border-b border-border p-3">
            <Button className="w-full" onClick={() => open.mutate()} disabled={open.isPending}>
              <MessageSquarePlus className="h-4 w-4" aria-hidden /> Hội thoại mới
            </Button>
          </div>
          <nav aria-label="Hội thoại của tôi" className="min-h-0 flex-1 overflow-y-auto">
            {list.isError && <ErrorBox error={list.error} onRetry={() => void list.refetch()} />}
            {list.data?.length === 0 && <Empty>Chưa có hội thoại nào.</Empty>}
            <ul>
              {list.data?.map((item) => (
                <li key={item.public_id}>
                  <Link
                    to={`/chat/${item.public_id}`}
                    className={cn(
                      "block border-b border-border px-3 py-2 text-sm hover:bg-muted",
                      item.public_id === publicId && "bg-muted",
                    )}
                  >
                    <span className="block truncate">{item.preview || "(chưa có tin nhắn)"}</span>
                    <span className="text-xs text-muted-foreground">{formatDateTime(item.started_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        </aside>
      )}
      <section className="min-h-0 flex-1 rounded-md border border-border bg-card" aria-label="Hội thoại">
        {publicId ? (
          <ConversationView key={publicId} publicId={publicId} loggedIn={loggedIn} />
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
            <p className="text-sm text-muted-foreground">
              {loggedIn
                ? "Chọn một hội thoại ở bên trái hoặc bắt đầu hội thoại mới."
                : "Bạn đang chat chưa đăng nhập. Trợ lý chỉ hỗ trợ các việc không cần xác minh danh tính, hoặc xác minh bằng mã OTP."}
            </p>
            <Button onClick={() => open.mutate()} disabled={open.isPending}>
              Bắt đầu hội thoại
            </Button>
            <InlineError error={open.error} />
            {!loggedIn && (
              <Link to="/login" className="text-sm text-primary underline">
                Đăng nhập
              </Link>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
