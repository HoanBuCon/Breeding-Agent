import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { ROUTES } from "@/lib/routes";
import type { ChatErrorView } from "./chatErrors";

export const WAITING_LABEL = "Trợ lý đang đọc yêu cầu của bạn...";

const DETACHED_TEXT = {
  stopped: "Đã ngừng chờ. Trợ lý vẫn đang xử lý yêu cầu, câu trả lời sẽ hiện ở đây khi xong.",
  received: "Tin nhắn đã tới máy chủ trước khi mất kết nối. Trợ lý vẫn đang xử lý, câu trả lời sẽ hiện ở đây khi xong.",
} as const;

export function PendingRow({ label, onStop }: { label: string; onStop: () => void }) {
  return (
    <div role="status" className="flex min-h-10 items-center gap-3 text-muted-foreground">
      <span>{label}</span>
      <Button size="sm" variant="secondary" onClick={onStop}>
        Dừng chờ
      </Button>
    </div>
  );
}

export function DetachedRow({ kind, onReload }: { kind: keyof typeof DETACHED_TEXT; onReload: () => void }) {
  return (
    <div role="status" className="flex min-h-10 flex-wrap items-center gap-3 text-muted-foreground">
      <span>{DETACHED_TEXT[kind]}</span>
      <Button size="sm" variant="secondary" onClick={onReload}>
        Tải lại tin nhắn
      </Button>
    </div>
  );
}

interface FailureRowProps {
  failure: ChatErrorView;
  loggedIn: boolean;
  retrying: boolean;
  loginFrom: string;
  onRetry: () => void;
  onNewConversation: () => void;
  openingNew: boolean;
}

export function FailureRow({
  failure,
  loggedIn,
  retrying,
  loginFrom,
  onRetry,
  onNewConversation,
  openingNew,
}: FailureRowProps) {
  const newButton = (
    <Button size="sm" variant="secondary" onClick={onNewConversation} loading={openingNew}>
      Mở hội thoại mới
    </Button>
  );
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 text-destructive">
      <span>{failure.message}</span>
      {failure.action === "retry" && (
        <Button size="sm" variant="secondary" onClick={onRetry} loading={retrying}>
          Thử lại
        </Button>
      )}
      {failure.action === "login_or_new" && (
        <>
          {!loggedIn && (
            <Button asChild size="sm" variant="secondary">
              <Link to={ROUTES.login} state={{ from: loginFrom }}>
                Đăng nhập
              </Link>
            </Button>
          )}
          {newButton}
        </>
      )}
      {failure.action === "new_conversation" && newButton}
    </div>
  );
}
