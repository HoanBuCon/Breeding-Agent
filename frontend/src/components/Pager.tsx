import { Button } from "@/components/ui/button";

interface PagerProps {
  /** Zero-based. */
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
}

/** Range and previous/next for a list the server pages; a page past the end offers the way back. */
export function Pager({ page, pageSize, total, onPageChange }: PagerProps) {
  if (total === 0) return null;
  const lastPage = Math.ceil(total / pageSize) - 1;
  if (page > lastPage) {
    return (
      <nav aria-label="Phân trang" className="mt-3 flex flex-wrap items-center gap-3">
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
    <nav aria-label="Phân trang" className="mt-3 flex flex-wrap items-center gap-3">
      <Button variant="outline" size="sm" disabled={page === 0} onClick={() => onPageChange(page - 1)}>
        Trang trước
      </Button>
      <span className="tabular-nums">
        {first}–{last} trong tổng {total}
      </span>
      <Button variant="outline" size="sm" disabled={page === lastPage} onClick={() => onPageChange(page + 1)}>
        Trang sau
      </Button>
    </nav>
  );
}
