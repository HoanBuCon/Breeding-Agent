import { AlertTriangle } from "lucide-react";
import type { SyncOverview } from "@/api/types";
import { formatDateTime } from "@/lib/format";
import { useNow } from "@/lib/useNow";

/** The sync process runs far more often than this; a longer silence means it is probably not running. */
const STALE_AFTER_MS = 5 * 60_000;

function runText({ last_run_started_at, last_run_finished_at, last_error }: SyncOverview): string {
  if (!last_run_started_at) return "Tiến trình đồng bộ chưa chạy lần nào.";
  if (!last_run_finished_at) return `Đang chạy, bắt đầu lúc ${formatDateTime(last_run_started_at)}.`;
  const outcome = last_error ? "dừng vì lỗi" : "đã xong";
  return `Lần chạy cuối ${formatDateTime(last_run_finished_at)}, ${outcome}.`;
}

/** When the sync last ran, whether it is running, and what stopped it. */
export function SyncRunSummary({ overview }: { overview: SyncOverview }) {
  const now = useNow();
  const lastSeen = overview.last_run_finished_at ?? overview.last_run_started_at;
  const stale = lastSeen !== null && now.getTime() - new Date(lastSeen).getTime() > STALE_AFTER_MS;
  const running = Boolean(overview.last_run_started_at) && !overview.last_run_finished_at;
  return (
    <div className="flex flex-col gap-1 text-cell">
      <p className="tabular-nums">{runText(overview)}</p>
      {overview.last_error && (
        <p className="break-words text-destructive">
          {running ? "Lỗi lần chạy trước: " : "Lỗi: "}
          {overview.last_error}
        </p>
      )}
      {stale && (
        <p role="status" className="flex items-start gap-1 text-warning">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          Đã hơn 5 phút không có lần chạy mới. Tiến trình đồng bộ có thể đã dừng.
        </p>
      )}
    </div>
  );
}
