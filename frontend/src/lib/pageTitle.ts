import { ROUTES } from "@/lib/routes";
export const APP_NAME = "Agent 67";

/** Names of the pages whose path is fixed; a record page is named by its number. */
const PAGE_NAMES: Record<string, string> = {
  [ROUTES.home]: "Trang chủ",
  [ROUTES.login]: "Đăng nhập",
  [ROUTES.chat]: "Chat",
  [ROUTES.tickets]: "Ticket",
  [ROUTES.approvals]: "Phê duyệt",
  [ROUTES.people]: "Nhân sự",
  [ROUTES.access]: "Quyền của tôi",
  [ROUTES.changePassword]: "Đổi mật khẩu",
  [ROUTES.desk]: "Hàng đợi",
  [ROUTES.audit]: "Nhật ký kiểm toán",
  [ROUTES.lockedAccounts]: "Tài khoản bị khóa",
  [ROUTES.trace]: "Trace hội thoại",
  [ROUTES.sync]: "Đồng bộ",
  [ROUTES.demoPhones]: "Danh sách điện thoại",
  [ROUTES.demoDocuments]: "Tài liệu nội bộ",
  [ROUTES.demoRights]: "Cây phân quyền",
};

const RECORD_PATH = /^\/(?:tickets|approvals|desk|demo\/documents|demo\/rights)\/([A-Za-z]{2,5}-?\d+)$/;

/** The browser tab title of a path, such as "Hàng đợi · Agent 67". Nothing typed by a person goes into it. */
export function pageTitle(pathname: string): string {
  const record = RECORD_PATH.exec(pathname)?.[1];
  const section = pathname.startsWith(`${ROUTES.chat}/`)
    ? ROUTES.chat
    : pathname.startsWith(`${ROUTES.trace}/`)
      ? ROUTES.trace
      : pathname;
  const name = record ?? PAGE_NAMES[section];
  return name ? `${name} · ${APP_NAME}` : APP_NAME;
}
