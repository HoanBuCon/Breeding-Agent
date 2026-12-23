"""Print what ``make`` can do, read from the ``##`` comments of the Makefile.

Vietnamese output goes through Python because ``echo`` in a Makefile recipe garbles accents on
Windows consoles that are not set to UTF-8, while Python writes to the console directly.
"""

import io
import re
import sys
from pathlib import Path

MAKEFILE = Path(__file__).resolve().parent.parent / "Makefile"
TARGET_LINE = re.compile(r"^([A-Za-z0-9_-]+):.*?##\s*(.+)$")
GROUP_LINE = re.compile(r"^##@\s*(.+)$")
NEXT_STEPS = (
    "Đã cài phụ thuộc, đồng bộ .env và bật PostgreSQL. Bước tiếp theo:",
    "  make db-reset   tạo database và nạp dữ liệu mẫu (sẽ hỏi xác nhận)",
    "  make demo       build giao diện rồi chạy tất cả tại http://127.0.0.1:8000",
    "  (khi sửa code: make api và make web ở hai cửa sổ, giao diện tại http://localhost:5173)",
)


def describe(makefile_text: str) -> list[str]:
    width = 0
    rows: list[tuple[str, str]] = []
    for line in makefile_text.splitlines():
        group = GROUP_LINE.match(line)
        target = TARGET_LINE.match(line)
        if group:
            rows.append(("", group.group(1)))
        elif target:
            rows.append((target.group(1), target.group(2).strip()))
            width = max(width, len(target.group(1)))
    return [f"  make {name:<{width}}  {text}" if name else f"\n{text}:" for name, text in rows]


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if "--next-steps" in sys.argv[1:]:
        print("\n".join(NEXT_STEPS))
        return
    print("Lệnh có sẵn (chạy từ thư mục gốc của repo):")
    print("\n".join(describe(MAKEFILE.read_text(encoding="utf-8"))))


if __name__ == "__main__":
    main()
