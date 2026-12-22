import { AlertCircle, Inbox, Loader2, ShieldAlert } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ApiError, describeError } from "@/api/client";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function Loading({ label = "Đang tải..." }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 p-6 text-sm text-muted-foreground">
      <Loader2 className="size-4 animate-spin" aria-hidden />
      {label}
    </div>
  );
}

export function PageLoading() {
  return <Loading label="Đang tải trang..." />;
}

function SkeletonBar({ className }: { className?: string }) {
  return <div className={cn("h-4 animate-pulse rounded-sm bg-muted", className)} />;
}

export function TableSkeleton({ rows = 6, columns = 4 }: { rows?: number; columns?: number }) {
  return (
    <div role="status" aria-label="Đang tải danh sách" className="rounded-md border border-border bg-card">
      {Array.from({ length: rows }, (_, row) => (
        <div key={row} className="flex items-center gap-4 border-b border-border px-4 py-3 last:border-b-0">
          {Array.from({ length: columns }, (_, column) => (
            <SkeletonBar key={column} className={column === 1 ? "flex-1" : "w-24"} />
          ))}
        </div>
      ))}
    </div>
  );
}

export function DetailSkeleton() {
  return (
    <div role="status" aria-label="Đang tải chi tiết" className="flex flex-col gap-4 rounded-md border border-border bg-card p-4">
      <SkeletonBar className="h-6 w-2/3" />
      <SkeletonBar className="w-full" />
      <SkeletonBar className="w-5/6" />
      <SkeletonBar className="w-1/2" />
    </div>
  );
}

interface StateBlockProps {
  icon: ReactNode;
  title: string;
  hint?: string;
  action?: ReactNode;
  role?: "alert" | "status";
  tone?: "neutral" | "danger";
}

function StateBlock({ icon, title, hint, action, role, tone = "neutral" }: StateBlockProps) {
  return (
    <div
      role={role}
      className={cn(
        "flex flex-col items-center gap-2 rounded-md border bg-card p-8 text-center",
        tone === "danger" ? "border-destructive" : "border-border",
      )}
    >
      <span className={tone === "danger" ? "text-destructive" : "text-muted-foreground"}>{icon}</span>
      <h2 className="text-base font-semibold">{title}</h2>
      {hint && <p className="max-w-prose text-muted-foreground">{hint}</p>}
      {action}
    </div>
  );
}

export function EmptyState({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return <StateBlock role="status" icon={<Inbox className="size-5" aria-hidden />} title={title} hint={hint} action={action} />;
}

export function NoMatchState({ subject, onClear }: { subject: string; onClear: () => void }) {
  return (
    <EmptyState
      title={`Không có ${subject} khớp bộ lọc.`}
      hint="Thử bỏ bớt điều kiện lọc."
      action={
        <Button variant="outline" onClick={onClear}>
          Xóa bộ lọc
        </Button>
      }
    />
  );
}

interface BackTo {
  to: string;
  label: string;
}

const DEFAULT_BACK: BackTo = { to: "/chat", label: "Về trang chat" };
const DEFAULT_NOT_FOUND_HINT = "Mục này không tồn tại, hoặc không thuộc về tài khoản của bạn.";

interface ErrorStateProps {
  error: unknown;
  onRetry?: () => void;
  backTo?: BackTo;
  notFoundHint?: string;
}

/** A missing or forbidden page cannot be fixed by retrying, so it gets its own block and no retry. */
export function ErrorState({ error, onRetry, backTo = DEFAULT_BACK, notFoundHint = DEFAULT_NOT_FOUND_HINT }: ErrorStateProps) {
  if (error instanceof ApiError && error.kind === "not_found") {
    return (
      <RestrictedState title="Không tìm thấy" hint={notFoundHint} backTo={backTo} />
    );
  }
  if (error instanceof ApiError && error.kind === "forbidden") {
    return <RestrictedState title="Không có quyền truy cập" hint="Tài khoản của bạn không được xem nội dung này." backTo={backTo} />;
  }
  return (
    <StateBlock
      role="alert"
      tone="danger"
      icon={<AlertCircle className="size-5" aria-hidden />}
      title="Không tải được dữ liệu"
      hint={describeError(error)}
      action={
        onRetry && (
          <Button variant="outline" onClick={onRetry}>
            Thử lại
          </Button>
        )
      }
    />
  );
}

/** A page the user cannot reach, whether it is missing or off limits, with a way out. */
export function RestrictedState({ title, hint, backTo }: { title: string; hint?: string; backTo: BackTo }) {
  return (
    <StateBlock
      role="alert"
      icon={<ShieldAlert className="size-5" aria-hidden />}
      title={title}
      hint={hint}
      action={
        <Button asChild variant="outline">
          <Link to={backTo.to}>{backTo.label}</Link>
        </Button>
      }
    />
  );
}

export function InlineError({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p role="alert" className="text-sm text-destructive">
      {describeError(error)}
    </p>
  );
}
