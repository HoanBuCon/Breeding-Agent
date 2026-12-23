"""A Markdown document covering every chunking rule, used to prove Markdown output is stable."""

FRONT_MATTER = """---
code: KB-900
title: Mẫu kiểm tra
kind: howto
visibility: public
owner: null
version: "1.0"
effective_date: 2026-01-01
---
"""

BODY = (
    "Lời mở đầu trước heading.\n\n# Chính\n\nĐoạn một.\n\nCác bước:\n\n1. Mở cổng\n2. Nhập mã\n\n"
    "## Con\n\n| a | b |\n| - | - |\n| 1 | 2 |\n\n```\n# không phải heading\n\ncode\n```\n\n"
    "### Cháu\n\n" + "\n\n".join(f"Đoạn dài số {i}: " + "chữ " * 90 for i in range(5)) + "\n\n"
    "# Chính hai\n\n- một\n- hai\n\n  tiếp\n\nKết.\n"
)

SAMPLE = FRONT_MATTER + BODY
