export const APP_NAME = "Agent 67";

/** Names of the pages whose path is fixed; a record page is named by its number. */
const PAGE_NAMES: Record<string, string> = {
  "/": "Trang chủ",
  "/login": "Đăng nhập",
  "/chat": "Chat",
  "/tickets": "Ticket của tôi",
  "/approvals": "Phê duyệt",
  "/people": "Nhân sự",
  "/access": "Quyền của tôi",
  "/change-password": "Đổi mật khẩu",
  "/desk": "Hàng đợi",
  "/desk/audit": "Nhật ký kiểm toán",
  "/desk/security-holds": "Tài khoản bị giữ",
  "/desk/trace": "Trace hội thoại",
};

const RECORD_PATH = /^\/(?:tickets|approvals|desk)\/([A-Za-z]{2,5}-\d+)$/;

/** The browser tab title of a path, such as "Hàng đợi · Agent 67". Nothing typed by a person goes into it. */
export function pageTitle(pathname: string): string {
  const record = RECORD_PATH.exec(pathname)?.[1];
  const section = pathname.startsWith("/chat/") ? "/chat" : pathname.startsWith("/desk/trace/") ? "/desk/trace" : pathname;
  const name = record ?? PAGE_NAMES[section];
  return name ? `${name} · ${APP_NAME}` : APP_NAME;
}
