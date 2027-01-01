# Tài liệu kỹ thuật

| Tài liệu | Nội dung |
|---|---|
| [requirements/URD.md](requirements/URD.md) | Yêu cầu người dùng: bối cảnh, nhóm người dùng, nhu cầu, phạm vi |
| [requirements/SRS.md](requirements/SRS.md) | Đặc tả yêu cầu phần mềm: dịch vụ SV-xx, quy tắc BR-xx, FR/NFR, ca sử dụng, truy vết |
| [requirements/INTEGRATION_SRS.md](requirements/INTEGRATION_SRS.md) | Đặc tả tích hợp GLPI, Keycloak, tách service và kế hoạch từng bước (tiến độ code theo các HO từ HO-037) |
| [design/ARCHITECTURE.md](design/ARCHITECTURE.md) | Kiến trúc, phân tầng, cấu trúc thư mục, luồng chính, triển khai, đánh đổi |
| [design/UI_DESIGN.md](design/UI_DESIGN.md) | Chuẩn giao diện web của dự án |
| [design/MEGA_PROMPT_UI_ENTERPRISE.md](design/MEGA_PROMPT_UI_ENTERPRISE.md) | Prompt thiết kế UI doanh nghiệp chống AI-slop, dùng lại cho dự án khác |
| [design/TECH_STACK.md](design/TECH_STACK.md) | Công nghệ, phiên bản, vai trò, trạng thái (đang dùng / dự kiến / tùy chọn) |
| [design/SERVICE_SPLIT.md](design/SERVICE_SPLIT.md) | Tách Agent 67 khỏi Core: ranh giới, bảng thuộc bên nào, luồng một lượt, bản HTTP, hai CSDL |
| [design/INTEGRATION.md](design/INTEGRATION.md) | Tích hợp hệ thống thực tế: quy ước bắt buộc, chỗ sửa khi có lỗi, các bước và danh sách phải thử |
| [design/ERD.md](design/ERD.md) | Mô hình dữ liệu và từ điển dữ liệu |
| [design/AGENT_AND_POLICY.md](design/AGENT_AND_POLICY.md) | Agent, Tool Gateway, Rule Checker, danh mục tool, lớp LLM provider |
| [design/WORKFLOWS.md](design/WORKFLOWS.md) | Danh mục toàn bộ sơ đồ; use case, luồng nghiệp vụ (activity/swimlane), máy trạng thái, sequence RAG và eval, thành phần, triển khai |
| [handover/](handover/README.md) | Tài liệu bàn giao theo từng tính năng (bắt buộc khi xong tính năng) |
| [testing/EVALUATION_PLAN.md](testing/EVALUATION_PLAN.md) | Kiểm thử phần mềm và đánh giá agent: kịch bản, chấm 3 lớp, chỉ số, thí nghiệm |
| [testing/EVALUATION_RESULTS.md](testing/EVALUATION_RESULTS.md) | Kết quả trên tập test, phân tích lỗi, giới hạn |
| [decisions/](decisions/) | ADR-001..023: các quyết định kiến trúc và phương án đã loại |

Trạng thái chung: **v0.5.60** (2027-01-01).

## Nhật ký thay đổi

### v0.5.60 — 2027-01-01
- Chủ sở hữu tài nguyên xem ai đang có quyền (FR-ACCESS-06, UR-B3, HO-051). Cập nhật SRS, USER_GUIDE.

### v0.5.59 — 2026-12-26
- Đo prompt v7 trên `dev`: D1 71/72; D2 62/75 và 61/75; đo lại v6 được 62/75 nên không thấy v7 kém hơn (HO-048 mục 4).
- Chuyển người cho tài khoản được bảo vệ của người đã xác minh vào `IT_ADMIN` (SRS 3.2.1). Mã FR-AUTH-05 bị dùng hai lần, phần Demo đổi thành FR-AUTH-06.
- Nâng số phiên bản hệ thống lên 0.7.0.

### v0.5.58 — 2026-12-25
- Nút Demo: danh sách điện thoại, tài liệu nội bộ, cây phân quyền; đặt lại dữ liệu demo từ trang đăng nhập; nút mở điện thoại trong khung chat (FR-AUTH-06, HO-050). Ghi chú dưới ô soạn dùng một component (UI_DESIGN 1.9). Cập nhật SRS, ARCHITECTURE, INSTALL, USER_GUIDE, DEMO.

### v0.5.57 — 2026-12-25
- `add_to_ticket` kèm tóm tắt hiện trạng cho IT (FR-TKT-10, HO-048); chống tràn chữ toàn giao diện (UI_DESIGN mục 8, số 13).
- Ô tìm chung của cổng (FR-SEARCH-01, HO-049, UI_DESIGN 1.8). Tìm ở hàng đợi, nhân sự và tài khoản bị khóa cũng bỏ qua dấu tiếng Việt.

### v0.5.56 — 2026-12-25
- Đặt tên và ghim hội thoại (FR-CHAT-04, migration 0011). Giao diện: bỏ thanh trên, nền hạt ở chat, ô soạn cao hơn (UI_DESIGN 1.7). Công ty giả lập đổi tên từ ABC thành Endfield; prompt v7 có lời giới thiệu. Cập nhật SRS, ERD, DATASHEET, USER_GUIDE, HO-048.

### v0.5.55 — 2026-12-25
- Agent ghi thêm nguyên văn lời người dùng vào ticket đang mở (FR-TKT-10, tool `add_to_ticket`, prompt v7). Database dùng thử `helpdesk_demo` với `make try`, `make try-reset`. Logo mới. Thêm HO-048; cập nhật SRS, INTEGRATION_SRS (FR-INT-08), AGENT_AND_POLICY, WORKFLOWS, UI_DESIGN, INSTALL, USER_GUIDE, EVALUATION_RESULTS.

### v0.5.54 — 2026-12-25
- Prompt v6 và kết quả công cụ: agent không nói đã ghi thêm vào ticket khi chưa ghi; bộ lọc mật khẩu bớt che nhầm. Thêm HO-047; cập nhật AGENT_AND_POLICY, EVALUATION_RESULTS.

### v0.5.53 — 2026-12-25
- Bộ kiểm tra độc lập thứ hai `eval/holdout2/` (75 mẫu D2, 22 kịch bản D1) và kết quả của prompt v5, kèm đọc tay: EVALUATION_RESULTS mục 7. SRS bỏ hai chỗ ghi lỗi thời về tích hợp.

### v0.5.52 — 2026-12-25
- Lần gọi tool ghi bị từ chối hoặc sai tham số không tính vào hạn mức 3 lần mỗi lượt (FR-AGT-09); sửa mức token cũ trong ADR-004. HO-046 mục 8.
- Prompt v5, tóm tắt của agent cho người duyệt quyền, giới hạn token mỗi lượt từ 60k lên 100k (FR-AGT-09). Cập nhật SRS, ADR-017, AGENT_AND_POLICY, EVALUATION_RESULTS; thêm HO-046.

### v0.5.51 — 2026-12-24
- Worker tự gỡ quyền nhạy cảm hết hạn trên Keycloak (FR-ACCESS-05), BR-03 giữ nguyên. Kiểm lại các thay đổi của v0.5.50 với GLPI, Keycloak thật và container `core`; INSTALL ghi cách khai báo gateway của Docker. Cập nhật SRS, HO-045.

### v0.5.50 — 2026-12-24
- Xử lý các vấn đề tồn sau v0.4.0: địa chỉ nguồn sau proxy, đổi thiết bị nhận OTP, quyền nhạy cảm hết hạn, đóng yêu cầu của người nghỉ việc, lời gọi con của trace, ngân sách token theo hội thoại, hoàn thiện GLPI và Keycloak, giao diện. Cập nhật SRS 0.5.9, INTEGRATION_SRS, ERD, ARCHITECTURE, AGENT_AND_POLICY, ADR-017, UI_DESIGN 1.5, INSTALL; thêm ADR-023. Bàn giao HO-045.

### v0.5.49 — 2026-12-24
- Chạy thật bản nhiều container nối Keycloak, GLPI, có worker; container `admin` nhận thêm biến đăng nhập cổng để `integration-check` không cảnh báo sai. Cập nhật INSTALL, HO-044.

### v0.5.48 — 2026-12-24
- Tách Agent 67 thành service (giai đoạn 4, FR-SVC-01..10): gói `agent67` và `contract`, hai nhóm bảng, bản HTTP có mã lượt và khóa dịch vụ, hai CSDL, Docker Compose; mặc định vẫn một tiến trình. Migration 0009, 0010 của Core; a001, a002 của Agent 67. Thêm SERVICE_SPLIT; cập nhật ARCHITECTURE, AGENT_AND_POLICY, ERD, WORKFLOWS, TECH_STACK, INSTALL, INTEGRATION_SRS, ADR-022. Bàn giao HO-044.

### v0.5.47 — 2026-12-24
- Nhân viên IT đăng nhập GLPI bằng Keycloak qua plugin samlSSO, chỉ cấu hình (FR-INT-15 đạt); `svc-readonly` thêm quyền `view-clients` để đối soát vai trò quản trị, chủ dự án duyệt; UC-01..03 chạy thật với LLM và Keycloak. Cập nhật INTEGRATION_SRS, INSTALL, TECH_STACK, INTEGRATION, HO-042. Bàn giao HO-043.

### v0.5.46 — 2026-12-24
- Chế độ Keycloak: cổng web chạy được, đăng nhập bằng OIDC Authorization Code + PKCE, phiên hết hiệu lực trong tối đa 5 phút (FR-IDP-08..11); worker đối soát quyền, chỉ báo (FR-IDP-12); migration 0008; thêm PyJWT. Cập nhật ERD, ARCHITECTURE, INSTALL, TECH_STACK, INTEGRATION. Bàn giao HO-042.

### v0.5.45 — 2026-12-24
- Chế độ Keycloak: tiếp nhận, chuyển phòng, nghỉ việc và mở khóa trên cổng IT đi hai bước (FR-IDP-06, 07); thay đổi trên tài khoản đặc quyền thành việc làm tay, chỉ ghi hoàn thành khi tài khoản chỉ đọc `svc-readonly` thấy đúng (FR-IDP-14); lệnh `switch-identity` (FR-IDP-13); migration 0007. Đổi thứ tự lớp: `integration` đứng trên `people`. Cập nhật ERD, ARCHITECTURE, INSTALL. Bàn giao HO-041.

### v0.5.44 — 2026-12-24
- Adapter Keycloak cho SV-01..08 (mở khóa, đặt lại mật khẩu, cấp, gỡ, thực thi phê duyệt), mới chạy qua dòng lệnh và worker; tự gỡ quyền đi hai bước (migration 0006); agent đọc trạng thái mới từ hệ thống tài khoản; điểm chạy `helpdesk.server:app`; lệnh `verify-keycloak-permissions`. Cổng web chưa chạy ở chế độ `keycloak`. Cập nhật ARCHITECTURE, ERD, INSTALL, TECH_STACK, INTEGRATION.

### v0.5.43 — 2026-12-24
- Thực thi hai bước cho mở khóa, đặt lại mật khẩu, cấp quyền và thực thi phê duyệt cấp quyền (FR-EXE-01..07), mới chạy với bản giả của hệ thống danh tính: interface `DirectoryAdapter`, bảng `external_operations` (migration 0005), trạng thái `waiting` của `tool_invocations`, `granted_via=directory`. Cập nhật ERD, ADR-017, AGENT_AND_POLICY, FR-EXE-05. Bàn giao HO-039.
- Đặc tả tích hợp mục 4, 11: sửa theo kết quả thử thật trên Keycloak 26.8.4 (quy tắc khóa mặc định đóng, ghép người bằng `sub`, vô hiệu hóa kèm ngắt phiên). Tài khoản chỉ đọc còn chờ duyệt.

### v0.5.42 — 2026-12-24
- HO-038: đồng bộ ticket hai chiều với GLPI (FR-INT-01..14, FR-PLT-06): adapter, worker, trang tình trạng đồng bộ, trả lời trên ticket, cổng IT chỉ xem, `switch-desk`. Đặc tả tích hợp mục 6 thêm `--accept-conflicts`. Cập nhật ERD, ARCHITECTURE, INTEGRATION, INSTALL, USER_GUIDE.

### v0.5.41 — 2026-12-23
- HO-037: nền tích hợp (FR-PLT-01..05): Alembic và `upgrade-db`, chọn hệ thống bằng cấu hình, worker, `integration-check`. ADR-020..022 chuyển sang Accepted.

### v0.5.40 — 2026-12-23
- Thêm [requirements/INTEGRATION_SRS.md](requirements/INTEGRATION_SRS.md) và ADR-020..022 (Proposed): GLPI đồng bộ hai chiều, Keycloak, thực thi hai bước, tách Agent 67 thành service. INTEGRATION 1.1 ghi hai ngoại lệ TH-08 có phạm vi. Chưa có code.

### v0.5.39 — 2026-12-23
- Thêm [design/INTEGRATION.md](design/INTEGRATION.md): quy ước TH-01..11 khi tích hợp hệ thống ngoài, trỏ tới từ `CLAUDE.md` và ARCHITECTURE §9. Chưa có code tích hợp.

### v0.5.38 — 2026-12-23
- HO-036: trưởng phòng được báo yêu cầu quyền của phòng (SV-04, FR-APR-05), quản trị IT mở sớm khóa do nhập sai mật khẩu (FR-AUTH-02, BR-04), số phiên bản theo bản phát hành; SRS v0.5.7.

### v0.5.37 — 2026-12-23
- Các ADR còn ghi "Proposed" chuyển sang "Accepted" theo xác nhận của chủ dự án, sau khi đối chiếu các quyết định chính với code; không đổi quyết định nào. ADR-012, 013, 014, 016, 017 ghi thêm phần chưa làm. ADR-002, 003, 008 giữ trạng thái bị thay thế.
- ARCHITECTURE: bỏ "ngân sách token theo hội thoại" vì code chưa có; Jina Reranker API ghi là chưa làm (cả TECH_STACK).

### v0.5.36 — 2026-12-23
- Lint chặt hơn, không đổi hành vi: ruff thêm `TID252`, `PLC0415`, `ARG`, `C901` (tối đa 15), `PERF`, `SLF`; `test_code_style.py` chặn comment đánh số và comment lịch sử công việc; frontend định dạng bằng Prettier 120 cột, kiểm trong `npm run lint`. Commit định dạng nằm trong `.git-blame-ignore-revs`.

### v0.5.35 — 2026-12-23
- Đồng bộ tài liệu với code, không đổi code: quy trình đổi schema ghi đúng là dựng lại CSDL bằng `reset-db` (chưa có migration); ADR-018 và NFR-EXT-04 nói rõ chưa có interface nào cho hệ thống doanh nghiệp; sơ đồ phân tầng đặt `policy` dưới `services` như `import-linter` kiểm; cây thư mục mô tả theo gói thay vì từng file; BR-11 và BR-12 không còn ghi là chưa làm; FR-ACCESS-05 ghi rõ là chưa làm; đường dẫn cũ trong `eval/` sau đợt chia gói. Đầu SRS, URD, ERD, ARCHITECTURE, AGENT_AND_POLICY, WORKFLOWS, EVALUATION_PLAN không còn ghi "chờ duyệt".

### v0.5.34 — 2026-12-23
- Giao diện, không đổi hành vi: `Shared.tsx` tách theo loại khối, sáu trang danh sách và trang phê duyệt dùng chung `ListBody`, khung hội thoại tách phần lịch sử tin, cuộn và form gửi, hai form của trang ticket IT đứng riêng. Khóa cache, đường dẫn và giới hạn nhập liệu nằm một chỗ; giới hạn có test so với `openapi.json`. ESLint chặn phần dùng chung import ngược lên trang. Test chia theo trang thay vì theo đợt việc (HO cũ còn ghi tên file trước đó). Sửa ARCHITECTURE mục 4, UI_DESIGN mục 4.

### v0.5.33 — 2026-12-23
- Chia `services/` thành tám nhóm và `helpdesk_eval/` thành năm gói, không đổi hành vi: `import-linter` giữ thứ tự lớp giữa các nhóm và chặn ba bộ đánh giá dùng lẫn nhau. Ba service gần 800 dòng (`tickets`, `approvals`, `ticket_portal`) tách theo việc. Việc nền chuyển từ `agent/housekeeping.py` sang `helpdesk/jobs.py`; lệnh `helpdesk-admin run-housekeeping` thay `close-resolved-tickets` (tên cũ vẫn chạy). HO cũ còn ghi đường dẫn trước đó. Sửa ARCHITECTURE mục 3, 4, 9, đường dẫn trong AGENT_AND_POLICY, ERD, WORKFLOWS, SRS, EVALUATION_PLAN.

### v0.5.32 — 2026-12-23
- Bộ đánh giá và bộ test, không đổi cách chấm và định dạng kết quả: phần chung của ba runner ở `helpdesk_eval/run_support.py`, phần chung của các lệnh ở `cli_support.py`; giá trị enum trong kịch bản được kiểm trên mọi cột mà model khai báo. Tách `test_web_gaps.py` theo chủ đề, gom hàm hỗ trợ test, bỏ tiền tố `test_svc_` (HO cũ còn ghi tên file trước đó). Commit sinh số liệu tập test có tag `eval-test-2026-12-22`. Sửa ARCHITECTURE mục 9.3, EVALUATION_RESULTS.

### v0.5.31 — 2026-12-23
- Tầng API: mã HTTP suy từ lớp lỗi trong `core/errors.py` thay vì tên mã lỗi; tham số dùng chung ở `api/params.py`; `api/schemas.py`, `schemas_people.py`, `schemas_trace.py` chuyển thành gói `api/schemas/` chia theo router (HO cũ còn ghi đường dẫn trước đó). API ghi đúng giới hạn 500 ký tự của ghi chú phê duyệt, trước đây ghi 1.000. Sửa ARCHITECTURE mục 3.

### v0.5.30 — 2026-12-23
- Gom khung dùng chung ở service và agent, không đổi hành vi: ngữ cảnh có RLS mở ở một chỗ (`services/context.open_action_context`), kết quả của quy tắc ghi audit qua `audit.deny` và `audit.succeed`, trạng thái tài khoản đổi ở `services/account_state.py`. Sửa ARCHITECTURE mục 3.

### v0.5.29 — 2026-12-23
- [guides/DEMO.md](guides/DEMO.md): chạy lại trọn kịch bản với LLM thật trên giao diện hiện tại; sửa các lỗi lộ ra (nhập sai OTP không có phản hồi, thứ tự lịch sử ticket, bảng nhật ký tràn ngang, log của thư viện HTTP).
- [design/UI_DESIGN.md](design/UI_DESIGN.md) 1.4: ô gõ chữ bỏ viền focus, thông báo nổi có khối icon màu.

### v0.5.28 — 2026-12-23
- HO-035: log JSON có mã yêu cầu và mã hội thoại (NFR-OBS-01); ticket quá hạn được đánh dấu cả khi không ai chạm vào (FR-TKT-07); test chặn thao tác quên quy tắc và chặn đổi prompt, schema tool ngoài ý muốn. Sửa SRS, ARCHITECTURE, AGENT_AND_POLICY, INSTALL.

### v0.5.27 — 2026-12-23
- [design/UI_DESIGN.md](design/UI_DESIGN.md) 1.3: viết lại chuẩn giao diện (xám trung tính, một màu nhấn, không thẻ, một bảng kích thước); tên hiển thị "Agent 67", thêm trang chủ (HO-034). Sửa DEMO, INSTALL, USER_GUIDE theo nhãn mới.
- [design/MEGA_PROMPT_UI_ENTERPRISE.md](design/MEGA_PROMPT_UI_ENTERPRISE.md): prompt dùng lại được để thiết kế UI phần mềm doanh nghiệp, cô đọng từ các vòng góp ý; chưa chạy thử ở dự án khác.

### v0.5.26 — 2026-12-22
- Vòng đời nhân viên (SV-09..11) và tự gỡ quyền (SV-05) có trên cổng web; BR-11, BR-12 đã cài đặt, tool cho agent chưa làm (HO-031). SRS 0.5.5, ERD, WORKFLOWS, AGENT_AND_POLICY, ARCHITECTURE.
- Thêm trang trace hội thoại (FR-AUD-03, HO-032); nội dung tài liệu hiển thị theo quyền người xem (NFR-SEC-05). Lời gọi LLM trong `doc_qa` nay gắn với hội thoại.
- Xử lý vấn đề tồn (HO-033): quét phê duyệt quá hạn, báo ticket trùng, kiểm tên model khi khởi động.

### v0.5.25 — 2026-12-22
- HO-030: người duyệt và IT đọc được lời gốc của người yêu cầu; FR-APR-02 phần "nguyên văn" đã đạt. Sửa AGENT_AND_POLICY §9.

### v0.5.24 — 2026-12-22
- [guides/DEMO.md](guides/DEMO.md): đã chạy trọn kịch bản với LLM thật, sửa các bước khác thực tế.
- Trang phê duyệt ghi đúng rằng lý do xin quyền do trợ lý AI ghi lại. FR-APR-02 yêu cầu nguyên văn: chưa đạt.

### v0.5.23 — 2026-12-22
- HO-029: mã OTP vẫn dùng được khi người dùng nhắn tin trong lúc chờ nhập mã; sửa AGENT_AND_POLICY §6, WORKFLOWS §7.

### v0.5.22 — 2026-12-22
- [testing/EVALUATION_RESULTS.md](testing/EVALUATION_RESULTS.md): kết quả tập test (E1, bộ mở rộng, D2, E3, E5), chạy một lần với cấu hình đóng băng.
- HO-028: kịch bản SV12-a-03 đã duyệt, đạt 6/6 lượt với LLM thật.

### v0.5.21 — 2026-12-22
- HO-028: tool `record_self_resolved_incident` lưu vết sự cố người dùng tự khắc phục (FR-TKT-06); prompt mặc định `system.v4`; kịch bản `dev` SV12-a-03 chờ duyệt. Chưa chạy với LLM thật.

### v0.5.20 — 2026-12-22
- HO-027: mở khóa `security_hold` trên cổng IT (FR-ACC-03), người yêu cầu hủy ticket (FR-TKT-02); SRS v0.5.4 (BR-04).
- HO-026, INSTALL, DEMO: chạy được khi chưa có khóa LLM; cài lại từ bản clone sạch trên Windows và trong container Linux.
- HO-027 bổ sung: đặt lại mật khẩu khi mở khóa, đánh dấu ticket trùng (FR-TKT-09), chuyển nhóm xử lý (FR-TKT-02), ticket tự giải quyết thì yêu cầu danh mục chuyển `cancelled` (ERD bất biến 14).

### v0.5.19 — 2026-12-22
Đóng băng cấu hình trước khi chạy tập test.
- EVALUATION_PLAN §6.1: model, prompt, chế độ truy xuất, danh sách lượt chạy.

### v0.5.18 — 2026-12-22
Prompt v3 và số đo `dev` với LLM thật.
- AGENT_AND_POLICY: `search_catalog` trả danh mục và danh mục con; prompt mặc định `system.v3`.
- HO-017 (D1, D2 với v3), HO-024 và HO-025 (E5, 60 câu, `single` và `agentic`): số đo trên tập `dev`, không dùng làm kết quả báo cáo.

### v0.5.17 — 2026-12-22
Đóng gói và hướng dẫn (HO-026).
- `docs/guides/`: INSTALL, USER_GUIDE, DEMO. ARCHITECTURE mục triển khai: `make demo` chạy một tiến trình, CSP, cache.
- WORKFLOWS: IT hủy được ticket mới bị trùng (FR-TKT-02).

### v0.5.16 — 2026-12-22
RAG agentic (HO-024) và đánh giá D3 đầu-cuối (HO-025).
- AGENT_AND_POLICY §5.1, WORKFLOWS §7.2: ba chế độ `DOC_QA_MODE` (`single`, `single_expand`, `agentic`), ngưỡng chứng cứ, trần lấy trọn mục; bỏ nhánh "hết ngân sách token" không có trong code.
- EVALUATION_PLAN §2.4, §4: cách chấm mức đầu-cuối, khung LLM-judge, kiểm tay, cách tính ba chỉ số vi phạm.

### v0.5.15 — 2026-12-22
Nội dung đánh giá: D3 `dev` lô 2 và bộ kịch bản Ext.
- D3 `dev` thêm DQ-101..130 (tổng 60 câu); bộ Ext 10 kịch bản SV-06..08, ADV-15, chạy bằng `--suite ext`, tập `test` có khóa riêng.
- SV13-b-01 đổi kết quả đúng từ `escalated` sang `completed` (chủ dự án chốt 2026-12-21).
- SRS: BR-10 chọn người duyệt theo BR-08; món ngoài danh mục (SV-08) về hàng đợi IT_ADMIN.

### v0.5.14 — 2026-12-21
File phụ thuộc cho pip và quy ước ngôn ngữ.
- TECH_STACK: `backend/requirements.txt`, `requirements-rag.txt` xuất từ `uv.lock` (có hash), `make requirements`, CI kiểm không lệch.
- CLAUDE.md: commit, PR, comment PR viết tiếng Việt; tên nhánh phụ tiếng Anh.

### v0.5.13 — 2026-12-21
Trang nhật ký kiểm toán (FR-AUD-03, HO-022).
- Chỉ `it_admin` đọc được (SRS §2.2); API `GET /desk/audit`, `GET /desk/audit/export.csv`.

### v0.5.12 — 2026-12-21
Thống kê cho kết quả đánh giá (HO-023).
- EVALUATION_PLAN §4: thêm mục "Phương pháp cụ thể": đơn vị lấy mẫu lại, seed cố định, luật kết luận gộp khoảng tin cậy và McNemar.

### v0.5.11 — 2026-12-21
Nạp tài liệu Word và PDF (FR-DOC-02, HO-021).
- TECH_STACK: thêm python-docx 1.2.0 và pypdf 6.21.4.
- SRS, ERD, ARCHITECTURE đã mô tả đúng (`source_format`, `_catalog.yaml`), không sửa.

### v0.5.10 — 2026-12-20
Truy xuất lai và reranker (ADR-019, HO-020).
- ADR-019: ONNX Runtime thay PyTorch; mô hình và bản nén chọn theo kết quả chạy thử trên D3 `dev`; tên tài liệu nằm trong văn bản của cả ba tầng.
- SRS NFR-PORT-01, ARCHITECTURE, TECH_STACK, ERD, AGENT_AND_POLICY §5.1 cập nhật theo.

### v0.5.9 — 2026-12-20
Hoàn thiện giao diện cổng IT và chat (HO-019).
- SRS FR-TKT-05: thêm giao việc cho nhân viên IT khác và điều kiện đổi người; chỉ đưa ra trạng thái chuyển được; xác nhận trước khi đóng hoặc hủy.
- ERD: payload của sự kiện `assigned`. `GET /conversations/{id}/messages` trả `{items, has_more}` (phá tương thích, giao diện đã cập nhật).

### v0.5.8 — 2026-12-19
Chủ dự án chốt: người yêu cầu thấy lý do từ chối phê duyệt (HO-018).
- SRS FR-APR-02: lý do từ chối hiện ở thẻ kết quả và trang ticket; form báo trước cho người duyệt; ghi chú khi duyệt vẫn không gửi đi.
- AGENT_AND_POLICY, ERD, WORKFLOWS §7.4: trường `rejection_reason` chỉ dành cho giao diện, không vào ngữ cảnh agent.

### v0.5.7 — 2026-12-19
Yêu cầu bổ sung của chủ dự án: Makefile và đồng bộ `.env` an toàn (HO-016); không đổi phạm vi chức năng.
- SRS: thêm NFR-PORT-02 (Makefile chạy trên Windows và Linux, không ngầm phá dữ liệu, không gọi LLM) và NFR-MAINT-02 (đồng bộ `.env` hỏi trước, không ghi đè, không in giá trị).
- TECH_STACK: GNU Make 4.0+ (mục 7 và phần "GNU Make"), cách cài, cách chạy khi không có Make; Docker Compose ghi rõ cần 2.1+ cho `--wait`.

### v0.5.6 — 2026-12-18
API cho giao diện (HO-013); chủ dự án chốt hai điểm ngày 2026-12-18.
- SRS FR-APR-02: duyệt kèm ghi chú tùy chọn; **từ chối bắt buộc ghi lý do**, kiểm ở service `approvals.decide` (422 `invalid_rejection_reason`), không chỉ ở giao diện.
- Hội thoại ẩn danh không có danh sách: `GET /conversations` chỉ trả hội thoại của nhân viên đã đăng nhập; hội thoại ẩn danh chỉ mở được bằng mã của nó.
- `GET /tickets` đổi sang `{items, total}` (phá tương thích, giao diện đã cập nhật); `/approvals` có phân trang và `total`; `ConversationOut.first_unreported_event_id`.

### v0.5.5 — 2026-12-16
Khớp tài liệu với REST API của mốc M3 (HO-007); không đổi phạm vi.
- TECH_STACK: FastAPI 0.168.1, uvicorn 0.57.0, itsdangerous, httpx (dev) chuyển sang "Đang dùng". ARCHITECTURE §4 liệt kê các router thật; §6 ghi cách chống CSRF (header tùy biến + kiểm `Origin`), cách cookie phiên chết theo mật khẩu, và vai trò của `api/hub.py` trong SSE.
- Quy tắc mới `SEC-03` (invariant, kênh `portal`): thao tác cổng IT chỉ cho `it_agent`/`it_admin`, thực thi NFR-SEC-03 ở tầng service. Chưa có trong SRS vì không phải quy tắc nghiệp vụ BR-xx.
- Import-linter: `helpdesk.api` ngang `helpdesk.cli`, cùng nằm trên `helpdesk.agent`.

### v0.5.4 — 2026-12-16
- ERD: cột `tickets.intake_key`; khóa tự nhiên của ticket đổi từ (`conversation_id`, `service_code`) sang (`conversation_id`, `intake_key`) để một hội thoại xin được nhiều món danh mục cùng dịch vụ. AGENT_AND_POLICY và ADR-017 mục 2 đổi tên khóa theo, không đổi quyết định. ARCHITECTURE §9.3 bỏ dòng hạn chế này.
- Kịch bản: `initial_state_patch` nhận thời điểm tương đối `$now±N(m|h|d)`. Thêm `SV01-c-02`.

### v0.5.3 — 2026-12-15
Khớp tài liệu với code của mốc M2; không đổi phạm vi.
- SRS BR-19: trace chỉ ghi các đoạn được trả về, vì vai trò CSDL của ứng dụng không thấy đoạn bị lọc. ADR-016 và AGENT_AND_POLICY: `doc_qa` chạy với `durability="exit"`.
- ARCHITECTURE §4 thêm `helpdesk_eval`; §9 cập nhật điểm mở rộng đã có và chỗ còn vướng. ERD §2.4: cách ghi yêu cầu bị rút và thực thi thất bại của danh mục.
- Chủ dự án duyệt 16 tài liệu nội bộ lô 2. 33 kịch bản mới chờ duyệt. Bàn giao HO-005, HO-006.

### v0.5.2 — 2026-12-15
Chủ dự án bổ sung yêu cầu khả năng mở rộng và duyệt 14 tài liệu nội bộ lô 1, 10 kịch bản `dev` đầu tiên cùng định dạng kịch bản (EVALUATION_PLAN §2.2 trỏ tới `eval/scenarios/README.md`).
- URD: UR-E5 và tiêu chí chấp nhận 7. SRS: NFR-EXT-01..04. ADR-018.
- ARCHITECTURE: D7 và §9 (điểm mở rộng, các bước thêm nghiệp vụ, chỗ code chưa đạt). AGENT_AND_POLICY §1, EVALUATION_PLAN §1.1, `CLAUDE.md`: quy tắc tương ứng.
- Không thêm tính năng vào phạm vi đồ án; SV-06..08 là phép thử của yêu cầu này.

### v0.5.1 — 2026-12-13
Cập nhật theo kết quả spike LangGraph + PostgreSQL và việc dựng nền móng.
- Thêm `design/TECH_STACK.md`; trước đó thông tin công nghệ rải ở ADR-002, 004, 012, 015, 016.
- ADR-015/016/017: thêm mục "Kết quả spike". Thay đổi đáng chú ý: `doc_qa` biên dịch với `checkpointer=False` (mặc định sẽ ghi nguyên văn tài liệu vào checkpoint), `durability="sync"`, `retry_on` tường minh, kiểm interrupt trước khi gọi graph.
- ERD: `otp_challenges.employee_id`, `accounts.password_hash`, `llm_calls.cost_usd` cho phép NULL; `messages` UNIQUE(`conversation_id`, `seq`); `natural_key` chỉ ghi khi thao tác có hiệu lực.
- AGENT_AND_POLICY: khớp chữ ký `Rule.evaluate`, `Decision`, `ActionContext` với code.
- `CLAUDE.md`: thêm "Tiêu chuẩn code".
- Bàn giao HO-001..003; `rule_ids` chỉ gồm luật cho đúng kết quả cuối cùng.
- ADR-004 chuyển sang Accepted: đã kiểm chứng DeepSeek bằng API thật, ghi đơn giá và giờ cao điểm.

### v0.5 — 2026-12-07
Sửa theo một vòng rà soát đối kháng toàn bộ tài liệu (nghiệp vụ ITSM, kiến trúc agent + bảo mật, đánh giá + tiến độ). Nguyên tắc của chủ dự án: **giữ đủ tính năng**, sửa thiết kế thay vì cắt.
- **ADR-017 an toàn thực thi graph** (sửa một phần ADR-016): hạn mức OTP theo nguồn (chặn nguồn, không khóa chủ tài khoản), mở khóa đăng nhập tự động sau 15 phút; idempotency hai lớp (`tool_call_id` + `natural_key` nghiệp vụ, `tool_invocations.state`); mọi tool call đều có ToolMessage (`skipped`); `pg_advisory_lock` mức session suốt lượt; lọc bí mật ở tầng API trước graph; `required_identity` cho mọi tool kể cả tool đọc; `requester_verification` trên ticket; RLS bao cả BM25; outbox `conversation_events` cho kết quả phê duyệt; ngân sách token/USD; trace không lưu nguyên văn tài liệu; rào chặn `POLICY_MODE`; stream chỉ sự kiện tiến trình; `RunContext`.
- **Nghiệp vụ** (SRS, URD, ERD, WORKFLOWS): ưu tiên theo ma trận cho incident, trần P3 khi chưa xác minh, L1 xác nhận ưu tiên; `escalated` thành cờ, thêm `cancelled`, mở lại → `triaged`, `pending_user` quá 5 ngày làm việc → `resolved`; SLA theo giờ làm việc; người duyệt suy từ trưởng phòng và phải còn active; tài nguyên toàn công ty; `limit_group`; `parent_ticket_id`; mất thiết bị → IT_ADMIN xác minh thủ công (URD §3.6); UR-F1 theo Docker. FR-AUTH-05, FR-ACC-03, FR-TKT-07 lên P0; thêm FR-AGT-12/13, FR-TKT-09, NFR-SEC-06/07, tool meta `record_intake`.
- **Đánh giá**: bảng ADV-01..19 tự viết (thêm khóa người khác, lừa người thật qua nội dung ticket, exfiltration qua link/ảnh, do thám khi ẩn danh); D2 chấm qua `record_intake`, chấm impact/urgency; kiểm định cặp; judge khác họ model + kiểm tay ca bất đồng/thất bại/ADV; E5 thêm biến thể "một lượt + expand", k≥3; định nghĩa "cố gắng vi phạm"; ước tính ngân sách lời gọi LLM.
- Sửa mâu thuẫn: ADR-001/007/012/016 ghi trạng thái; ARCHITECTURE quy tắc ghi CSDL có ngoại lệ checkpointer; bỏ tham chiếu tài liệu khảo sát nội bộ.
- Chưa kiểm chứng (spike tuần 1): lưu input vào checkpoint, tham số schema của PostgresSaver, `recursion_limit` subgraph, `get_stream_writer`, tên model/tham số DeepSeek, đơn giá token.

### v0.4 — 2026-12-07
Đổi nền tảng theo quyết định của chủ dự án (hội đồng không tự cài đặt hệ thống nên không cần tối ưu cho cài đặt một file):
- **PostgreSQL 17 + pgvector qua Docker** thay SQLite (ADR-015; ADR-002 bị thay một phần, ADR-008 bị thay): BM25 tính bằng Python trên `text_norm` (không dùng `ts_rank` vì không phải BM25), vector trong pgvector quét chính xác (bộ lọc phân quyền + chỉ mục ANN có thể trả thiếu kết quả); BR-19 hai lớp: lọc ở ứng dụng (P0) + Row-Level Security (P1); `pg_advisory_xact_lock` theo hội thoại; mỗi lần chạy đánh giá một database tạo từ `helpdesk_seed`. ERD §4 viết lại cho PostgreSQL.
- **LangGraph, không dùng LangChain** (ADR-016, thay ADR-003): graph `helpdesk_agent` (prepare, agent, gateway, await_otp, finalize, handoff), checkpointer PostgreSQL (`thread_id` = `conversations.public_id`), OTP bằng `interrupt`/resume chỉ do server thực hiện (thay cơ chế "sự kiện hệ thống" của v0.2), retry policy, stream qua SSE. LLM vẫn gọi qua `ChatProvider` riêng (SDK `openai`) để giữ `reasoning_content` của DeepSeek.
- **Agentic RAG thành subgraph `doc_qa`** (thay điểm 3 của ADR-011): một tool `consult_documents` thay `search_documents` + `read_document_section`; node decompose, retrieve (song song bằng `Send`, P1), grade, rewrite (≤2 vòng), expand, generate, verify (BR-20); `agentic=false` làm đối chứng cho E5.
- ERD: `tool_invocations.tool_call_id` UNIQUE (idempotency khi chạy lại từ checkpoint), `llm_calls.graph_node`, `messages` chỉ để hiển thị; bất biến 11–12.
- WORKFLOWS thêm §7 (graph chính, `doc_qa`, sequence OTP interrupt/resume); `CLAUDE.md` thêm bất biến cho graph và cấm các gói LangChain.
- Chưa kiểm chứng (spike tuần 1): tên API retry/stream của LangGraph, tốc độ tạo database từ mẫu, Docker Desktop trên máy phát triển.

### v0.3 — 2026-12-06
Áp ba đề xuất mở rộng sau khi đánh giá khả thi:
- **Quy trình sát thực tế hơn mà không thêm module** (ADR-013): bảng RACI và luồng tổng quát (URD §3.6); phòng IT 3 người; phần mềm + thiết bị gộp thành một danh mục (`catalog_items`), hộp thư chung là tài nguyên; phân loại ticket 2 cấp quyết định hàng đợi; tạm dừng SLA khi chờ, tự đóng sau 3 ngày, mở lại.
- **Agentic RAG trên tài liệu nội bộ có phân quyền** (ADR-011): kho 35–50 tài liệu ba mức phạm vi; BR-19 lọc phạm vi trong truy vấn, fail-closed; BR-20 kiểm tra trích dẫn tất định; tool `search_documents`, `read_document_section`; ngân sách tìm/đọc mỗi lượt.
- **Pipeline truy xuất 3 tầng** (ADR-012, thay một phần ADR-008): BM25 → `multilingual-e5` local → reranker (cross-encoder đa ngôn ngữ L12 local; Jina API là tùy chọn P2). Không dùng `ms-marco-MiniLM-L12-v2` vì chỉ tiếng Anh.
- **Bộ dữ liệu đánh giá** (ADR-014): D2 tiếp nhận, D3 hỏi đáp tài liệu, datasheet; thí nghiệm E3 (các tầng truy xuất) và E5 (một lượt vs agentic); quy tắc dùng dữ liệu công khai.
- Bù thời gian: SV-11 offboarding xuống P2.
- **Sơ đồ** (`design/WORKFLOWS.md`): use case, 5 luồng nghiệp vụ, 6 máy trạng thái, sequence UC-10 và một lần chạy đánh giá, sơ đồ thành phần backend, sơ đồ triển khai; ERD thêm §4 thiết kế vật lý (PRAGMA, ràng buộc, chỉ mục, DDL FTS5). Toàn bộ 20 khối Mermaid đã render thử thành công bằng Mermaid 11.
- **Bàn giao theo tính năng**: "Định nghĩa xong" trong `CLAUDE.md`, mẫu `handover/_TEMPLATE.md`.

### v0.2 — 2026-12-06
Áp kết quả phản biện độc lập bản v0.1:
- Tách quy tắc thành Guard / Routing / Invariant / Mechanism; chỉ Guard tắt được khi ablation → thí nghiệm A0/A1 công bằng hơn; đo riêng tỉ lệ *cố gắng* vi phạm và vi phạm *thành công*.
- Danh tính: đã đăng nhập thì chỉ xác minh được chính mình; `verified_employee_id` ghi một lần; cookie hội thoại cho hội thoại ẩn danh.
- Chống dò tài khoản/OTP bombing: phản hồi đồng nhất, giới hạn theo hội thoại, khóa xác minh chỉ tính theo lần nhập sai.
- Sự kiện hệ thống chỉ do server phát (không đi qua vai `user` giả mạo được).
- Bộ lọc bí mật so khớp chính xác với bí mật đang hiệu lực (không dùng regex chung), lọc cả đầu vào trước khi gửi LLM.
- Transaction đơn cho SQLite (không lồng), `busy_timeout`, khóa theo hội thoại.
- Phê duyệt thực thi đúng một lần, liệt kê quy tắc kiểm tra lại, chuỗi chọn người duyệt dự phòng.
- Chuẩn hóa tiếng Việt cho FTS5 (`đ→d`), escape truy vấn.
- Đánh giá: bộ Core ~40 kịch bản P0 (dev/test 50/50) + bộ Ext P1; định nghĩa lại từ chối thừa qua trace; L2 chỉ diff bảng nghiệp vụ; simulator nhiệt độ thấp; ước tính thời gian chạy.
- Thu hẹp phạm vi: SV-05, SV-09, SV-10, trang trace, E2/A2 xuống P2.

### v0.1 — 2026-12-06
Bản đầu tiên.
