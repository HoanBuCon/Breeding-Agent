import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { PAGE_SIZES } from "@/lib/useSearchParam";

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
}

/**
 * Range, previous/next and the rows per page for a list the server pages; a page past the end offers
 * the way back. The ends use `aria-disabled` instead of `disabled`, so a button the keyboard user just
 * pressed keeps focus when it turns out to be the last one.
 */
export function Pager({ page, pageSize, total, onPageChange, onPageSizeChange, loading }: PagerProps) {
  if (total === 0) return null;
  const lastPage = Math.ceil(total / pageSize) - 1;
  if (page > lastPage && !loading) {
    return (
      <nav aria-label="Phân trang" className="mt-3 flex shrink-0 flex-wrap items-center gap-3">
        <p role="status">Trang này không có dữ liệu (tổng {total}).</p>
        <Button variant="outline" size="sm" onClick={() => onPageChange(lastPage)}>
          Về trang cuối
        </Button>
      </nav>
    );
  }
  const first = page * pageSize + 1;
  const last = Math.min((page + 1) * pageSize, total);
  return (
    <nav aria-label="Phân trang" className="mt-3 flex shrink-0 flex-wrap items-center gap-3">
      <Button variant="outline" size="sm" aria-disabled={page === 0} onClick={() => page > 0 && onPageChange(page - 1)}>
        Trang trước
      </Button>
      <span className="tabular-nums" aria-live="polite">
        {loading ? "Đang tải..." : `${first}–${last} trong tổng ${total}`}
      </span>
      <Button variant="outline" size="sm" aria-disabled={page >= lastPage} onClick={() => page < lastPage && onPageChange(page + 1)}>
        Trang sau
      </Button>
      {onPageSizeChange && (
        <label className="ml-auto flex items-center gap-2">
          Số dòng mỗi trang
          <Select className="w-20" value={pageSize} onChange={(event) => onPageSizeChange(Number(event.target.value))}>
            {PAGE_SIZES.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </Select>
        </label>
      )}
    </nav>
  );
}
