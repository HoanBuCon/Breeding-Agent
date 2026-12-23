# HO-021 — Nạp tài liệu Word (.docx) và PDF dạng văn bản

> Ngày: 2026-12-21 · Nhánh: `feat/knowledge-docx-pdf` · Mốc ROADMAP: T5 (P1, nạp docx/pdf) · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Lệnh `ingest-docs` nạp thêm file `.docx` và PDF có lớp chữ trong `knowledge/`, metadata ở `knowledge/_catalog.yaml` (hai định dạng này không có front matter). Markdown giữ nguyên.
- Truy vết: FR-DOC-02 (P1), FR-DOC-03 và BR-19 (mọi đoạn kế thừa phạm vi của tài liệu), bảng `documents` (`source_format` = `md` | `docx` | `pdf`), `document_acl`, `document_chunks`.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Đọc Word | `services/knowledge/docx_reader.py` | Heading từ style `Title` (cấp 0) và `Heading 1..9`; đoạn có style `List*` hoặc thuộc tính đánh số thành mục `- `; mỗi dòng bảng thành một dòng `\| a \| b \|`; ô gộp ngang chỉ đọc một lần |
| Đọc PDF | `services/knowledge/pdf_reader.py` | Quy tắc nhận heading ghi ở docstring đầu file (mục 3) |
| Chuẩn hóa chữ | `services/knowledge/text_clean.py` | NFC, bỏ ký tự điều khiển, bỏ thẻ giả `<<DỮ_LIỆU>>`/`<<SỰ_KIỆN_HỆ_THỐNG>>`, gộp khoảng trắng (cùng quy tắc với Markdown) |
| Danh mục metadata | `services/knowledge/catalog.py` | `_catalog.yaml`: `documents:` ánh xạ đường dẫn tương đối tới các trường như front matter (kiểm bằng cùng `DocumentMeta`, cấm khóa lạ). Không có file hoặc file rỗng là hợp lệ |
| Ghép thành `ParsedDocument` | `services/knowledge/binary_documents.py` | Một pipeline: reader trả danh sách phần tử, `chunk_outline` cắt đoạn, sau đó đi cùng đường `ingest_knowledge` với Markdown |
| Cắt đoạn theo outline | `services/knowledge/chunking.py` (`chunk_outline`, `HeadingElement`, `BlockElement`) | Dùng chung `_pack`/`_merge_blocks` với `chunk_body`; không đi qua bộ quét dòng Markdown nên đoạn Word/PDF bắt đầu bằng `#` hay dấu rào code không bị hiểu nhầm |
| Nạp | `services/knowledge/ingest.py` | `_parse_all` đọc catalog, Markdown, docx/pdf rồi báo mọi lỗi một lần; `source_format` lấy từ tài liệu; thêm `binary_source_files`, `has_knowledge_sources` (CLI seed dùng hàm này thay cho `any(source_files)`) |
| `ParsedDocument` | `services/knowledge/markdown.py` | Thêm `source_format` (mặc định `md`) và `source_sha256` (chỉ docx/pdf); tách `validate_meta` dùng chung |
| Phụ thuộc | `backend/pyproject.toml`, `uv.lock`, `docs/design/TECH_STACK.md` | `python-docx` 1.2.0 (MIT, kéo `lxml` 6.2.1), `pypdf` 6.21.4 (BSD-3) |
| Test | `tests/unit/knowledge/test_{docx_reader,pdf_reader,catalog,chunk_outline,knowledge_sources}.py`, `tests/integration/knowledge/test_ingest_office_documents.py`, `tests/support/{office_files,golden_sample}.py` | File docx tạo bằng python-docx; PDF dựng tay trong test (xem mục 3), không có file nhị phân nào trong repo |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- **Không lệch tài liệu**: SRS FR-DOC-02, ERD (`source_format`), ARCHITECTURE (`_catalog.yaml`) đã mô tả đúng điều này nên không sửa; chỉ thêm dòng thư viện vào TECH_STACK.
- **Khuôn `_catalog.yaml`**: khóa gốc duy nhất `documents`; mỗi mục khóa theo đường dẫn tương đối với `knowledge/` (dấu `/`). Lỗi được báo gộp: file docx/pdf không có mục, mục không có file, mục trỏ file `.md` hoặc đuôi khác, mục sai trường, trùng mã (giữa mọi định dạng), file hỏng hoặc không có chữ. Có lỗi nào thì không nạp gì (fail-closed). Tài liệu `restricted` thiếu `audience` bị từ chối ở bước kiểm; nếu hàng ACL mất về sau thì tài liệu vẫn không ai đọc được (có test).
- **`content_hash`**: thêm khóa `source_sha256` (SHA-256 byte file) chỉ cho docx/pdf; metadata trong catalog đã nằm sẵn trong hash. Với Markdown không thêm khóa nào, nên hash giữ nguyên. Đã so hash toàn bộ `knowledge/**/*.md` giữa `develop` và nhánh này: trùng khớp (`a0173f22...`), và test khóa cứng hash của một mẫu Markdown.
- **`CHUNKING_VERSION` giữ 2**: đầu ra Markdown không đổi. Nếu sau này đổi cách trích chữ docx/pdf thì phải tăng (ghi chú trong code).
- **Heading PDF** (tất định, theo từng dòng, dòng dài tối đa 100 ký tự):
  - `Phần`, `Chương`, `Mục`, `Điều` + số (Ả Rập hoặc La Mã) rồi hết dòng, hoặc `.` `:` `-` kèm tiêu đề: cấp 1, 2, 3, 4. Câu thường như "Điều này áp dụng..." không khớp.
  - Số nhiều cấp (`1.2`, `2.1.3`) + tiêu đề viết hoa chữ đầu, không kết thúc bằng `. , ; :`: cấp bằng số thành phần.
  - `N.` + tiêu đề toàn chữ in hoa: cấp 1. `1. Mở Outlook` là bước, không phải heading.
  - Các dòng còn lại nối thành đoạn cho tới heading hoặc mục danh sách; ký tự đầu dòng (`-`, `*`, dấu chấm tròn, gạch ngang dài...) thành `- `; `1.`/`1)` giữ nguyên. Dòng chỉ có số trang (`12`, `Trang 2`, `3/10`) bị bỏ.
- **PDF trong test**: không thêm thư viện dev và không commit file PDF; `tests/support/office_files.py` dựng PDF tối thiểu (font Helvetica không nhúng, bảng ToUnicode ánh xạ mã một byte sang Unicode) để `pypdf` trích ra tiếng Việt đủ dấu.
- File `~$...` (khóa tạm của Word), `README.*`, và file bắt đầu bằng `_` bị bỏ qua cho cả ba định dạng.

## 4. Cách chạy và kiểm chứng
```
cd backend
uv run ruff format --check . ../scripts   # 377 files already formatted
uv run ruff check . ../scripts            # All checks passed!
uv run pyright                            # 0 errors, 0 warnings, 0 informations
uv run lint-imports                       # Contracts: 3 kept, 0 broken.
HELPDESK_TEST_DB=helpdesk_test_docx_a uv run pytest tests/integration   # 1362 passed, 11 deselected
HELPDESK_TEST_DB=helpdesk_test_docx_b uv run pytest tests --ignore=tests/integration   # 1501 passed, 5 skipped
```
- Tổng 2863 test đạt, 5 bỏ qua (skip có sẵn: thiếu `huggingface_hub`, symlink trên Windows), 11 bị loại theo cấu hình mặc định. Lượt tích hợp chạy trước khi thêm một test PDF về ký tự đầu dòng; test đó và toàn bộ `tests/unit/knowledge` đã chạy lại sau đó và đạt.
- Thử làm sai 8 chỗ (bỏ `source_sha256` khỏi hash, bỏ kiểm trùng mã, bỏ qua file `~$`, ghi cứng `source_format = md`, bỏ điều kiện chữ hoa của heading PDF, không bỏ số trang, sai khóa gốc catalog, bỏ gộp ô): 7 chỗ làm test đỏ ngay; chỗ gộp ô ban đầu không bị bắt nên đã thêm test, chưa chạy lại phép thử sai đó sau khi thêm.
- Đọc thử 3 file `.docx` thật (mẫu biểu có sẵn trong workspace, không đưa vào repo): đọc được, không lỗi; các file này không dùng style heading của Word nên không kiểm được nhận heading trên file thật.
- PDF in từ Microsoft Edge (headless, từ HTML) đọc đúng heading và dấu tiếng Việt, nhưng mục `<ul>` không có ký tự đầu dòng trong lớp chữ, nên các mục bị gộp thành một đoạn. Tech-lead đã kiểm ngày 2026-12-21.
- **Chưa kiểm chứng**: PDF do phần mềm thật xuất (Word, LibreOffice, in từ trình duyệt); không tìm thấy PDF thật trên máy để thử, mọi test PDF dùng file tự dựng. Chưa chạy `ingest-docs` bằng CLI trên `knowledge/` kèm docx/pdf thật; chưa chạy embedding/rerank trên chunk từ docx/pdf (cùng đường code với Markdown nên không kỳ vọng khác, nhưng chưa đo).

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- PDF quét (không có lớp chữ), ảnh, bảng trong PDF (chữ trong bảng thành dòng văn bản thường), PDF mã hóa, cột chữ nhiều cột (thứ tự đọc do `pypdf` quyết định), ngắt từ bằng dấu gạch nối cuối dòng: không hỗ trợ. PDF không có chữ hoặc mã hóa bị từ chối kèm tên file.
- Word: không đọc header/footer, chú thích cuối trang, hộp văn bản, ảnh, bảng lồng nhau; danh sách đánh số kiểu Word thành `- ` (mất số thứ tự); nếu tài liệu không dùng style heading của Word thì không có heading (đoạn mang tiêu đề của catalog).
- Không có dòng trống đáng tin trong chữ trích từ PDF nên ranh giới đoạn văn PDF chỉ dựa vào heading và mục danh sách.
- Một đoạn Word/PDF dài hơn 1200 ký tự bị cắt giữa các dòng theo quy tắc chung của `_split_oversized`, chỉ áp dụng cho khối có nhiều dòng; đoạn một dòng quá dài vẫn thành một đoạn quá cỡ (giống Markdown).
- Chưa có tài liệu docx/pdf nào trong `knowledge/` thật: thêm nội dung cần chủ dự án duyệt và sẽ đổi tập đánh giá D3.

## 6. Điểm cần chú ý cho người làm tiếp
- Thêm định dạng mới: viết reader trả `tuple[Element, ...]`, đăng ký ở `binary_documents._READERS`; `ingest.py` không cần rẽ nhánh.
- `source_files` vẫn chỉ trả Markdown vì `helpdesk_eval.docqa_dataset` dùng nó để đọc front matter; dùng `has_knowledge_sources` hoặc `binary_source_files` khi cần các định dạng khác.
- Đổi cách trích chữ docx/pdf mà không đổi file hay catalog thì hash không đổi: phải tăng `CHUNKING_VERSION`.
- Code đọc `paragraph._p.pPr` và `cell._tc` của python-docx (không có API công khai tương ứng); nâng phiên bản python-docx thì chạy lại test reader.

## 7. Bước tiếp theo đề xuất
- Thử `ingest-docs` với vài file docx/pdf thật do chủ dự án cung cấp (đặc biệt PDF xuất từ Word) để chỉnh quy tắc heading nếu cần.
- Nếu cần PDF quét: ADR riêng về OCR (hiện ngoài phạm vi).
