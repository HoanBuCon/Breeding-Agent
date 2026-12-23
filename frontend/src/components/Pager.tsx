import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { Tooltip } from "@/components/ui/tooltip";
import { PAGE_SIZES } from "@/lib/useSearchParam";
import { cn } from "@/lib/utils";

const BAR =
  "flex shrink-0 flex-wrap items-center justify-end gap-x-3 gap-y-1 border-t border-border px-(--page-gutter) py-1 text-cell";

interface PagerProps {
  /** Zero-based. */
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
  /** Without it the page size is fixed and no selector is shown. */
  onPageSizeChange?: (pageSize: number) => void;
  /** The next page is on its way: the range is not shown, because the rows on screen are still the old ones. */
  loading?: boolean;
  className?: string;
}

/**
 * Range, previous/next and the rows per page for a list the server pages; a page past the end offers
 * the way back. The ends use `aria-disabled` instead of `disabled`, so a button the keyboard user just
 * pressed keeps focus when it turns out to be the last one.
 */
export function Pager({ page, pageSize, total, onPageChange, onPageSizeChange, loading, className }: PagerProps) {
  if (total === 0) return null;
  const lastPage = Math.ceil(total / pageSize) - 1;
  if (page > lastPage && !loading) {
    return (
      <nav aria-label="Phân trang" className={cn(BAR, className)}>
        <p role="status">Trang này không có dữ liệu (tổng {total}).</p>
        <Button variant="secondary" size="sm" onClick={() => onPageChange(lastPage)}>
          Về trang cuối
        </Button>
      </nav>
    );
  }
  const first = page * pageSize + 1;
  const last = Math.min((page + 1) * pageSize, total);
  return (
    <nav aria-label="Phân trang" className={cn(BAR, className)}>
      {onPageSizeChange && (
        <label className="mr-auto flex items-center gap-2 text-muted-foreground">
          <span className="max-sm:sr-only">Số dòng mỗi trang</span>
          <Select value={pageSize} onChange={(event) => onPageSizeChange(Number(event.target.value))}>
            {PAGE_SIZES.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </Select>
        </label>
      )}
      <span className="tabular-nums" aria-live="polite">
        {loading ? "Đang tải..." : `${first}–${last} trong tổng ${total}`}
      </span>
      <span className="flex gap-1">
        <Tooltip content="Trang trước">
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="Trang trước"
            aria-disabled={page === 0}
            onClick={() => page > 0 && onPageChange(page - 1)}
          >
            <ChevronLeft className="size-4" aria-hidden />
          </Button>
        </Tooltip>
        <Tooltip content="Trang sau">
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="Trang sau"
            aria-disabled={page >= lastPage}
            onClick={() => page < lastPage && onPageChange(page + 1)}
          >
            <ChevronRight className="size-4" aria-hidden />
          </Button>
        </Tooltip>
      </span>
    </nav>
  );
}
