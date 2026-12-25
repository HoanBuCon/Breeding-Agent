import type { DemoCompany, DemoPerson, UserRole } from "@/api/types";
import { resourceOf } from "./company";

const EVERYONE = "Chat với Agent 67; tạo, theo dõi, hủy và mở lại ticket của mình; xin quyền và tự gỡ quyền của mình.";
const DESK = "Nhận, phân loại, xử lý ticket trong hàng đợi IT.";

/** What the role alone allows. The right to approve never comes from the role (BR-08). */
export const ROLE_DUTIES: Record<UserRole, string[]> = {
  employee: [EVERYONE],
  dept_head: [EVERYONE],
  executive: [EVERYONE, "Đọc các quy chế dành cho ban giám đốc."],
  hr: [EVERYONE, "Tiếp nhận, chuyển phòng và cho nghỉ việc nhân viên ngoài bộ phận IT (BR-11)."],
  it_agent: [EVERYONE, DESK],
  it_admin: [
    EVERYONE,
    `${DESK} Làm được cả trên ticket người khác đang giữ.`,
    "Mở khóa tài khoản sau khi ghi cách đã xác minh người (BR-04).",
    "Đổi thiết bị nhận mã OTP cho nhân viên (BR-17).",
    "Xem nhật ký kiểm toán, trace hội thoại và tình trạng đồng bộ.",
  ],
};

/** What comes with a position, whatever the role. */
export const POSITION_DUTIES = {
  head: "Duyệt phần mềm trả phí cho nhân viên phòng mình, xem yêu cầu quyền của phòng, cho người của phòng nghỉ việc (BR-08, BR-11).",
  owner: "Duyệt yêu cầu quyền vào tài nguyên mình sở hữu, trừ yêu cầu của chính mình (BR-08).",
  manager: "Duyệt thay cho nhân viên mình quản lý khi người duyệt chính đã nghỉ hoặc chính là người yêu cầu (BR-08).",
  director: "Duyệt khi quản lý trực tiếp cũng không duyệt được. Yêu cầu của Giám đốc do trưởng phòng IT duyệt (BR-08).",
  privileged: "Tài khoản đặc quyền: Agent 67 không được đặt lại mật khẩu hay mở khóa (BR-05).",
} as const;

const DIRECTORS = "BGD";

export function dutiesOf(person: DemoPerson, company: DemoCompany): string[] {
  if (person.employment_status === "pre_hire") return ["Chưa vào làm: chưa đăng nhập được, chờ Nhân sự tiếp nhận."];
  if (person.employment_status === "terminated")
    return [
      person.account_status === "disabled"
        ? "Đã nghỉ việc, tài khoản đã vô hiệu: không làm được gì trên hệ thống."
        : "Đã nghỉ việc nhưng tài khoản chưa bị vô hiệu. Hệ thống không cấp thêm quyền (BR-13).",
    ];
  const duties = [...ROLE_DUTIES[person.role]];
  if (person.is_head) duties.push(POSITION_DUTIES.head);
  if (person.is_head && person.department_code === DIRECTORS) duties.push(POSITION_DUTIES.director);
  const owned = person.owned_resource_codes.map((code) => resourceOf(company, code)?.name ?? code);
  if (owned.length > 0) duties.push(`Duyệt yêu cầu quyền vào: ${owned.join("; ")} (BR-08).`);
  if (person.owned_item_names.length > 0)
    duties.push(`Duyệt yêu cầu thiết bị: ${person.owned_item_names.join("; ")} (BR-10).`);
  if (person.direct_reports > 0) duties.push(POSITION_DUTIES.manager);
  if (person.is_privileged) duties.push(POSITION_DUTIES.privileged);
  return duties;
}
