/** Every address of the app. */
export const ROUTES = {
  home: "/",
  login: "/login",
  changePassword: "/change-password",
  chat: "/chat",
  tickets: "/tickets",
  approvals: "/approvals",
  people: "/people",
  access: "/access",
  desk: "/desk",
  audit: "/desk/audit",
  trace: "/desk/trace",
  lockedAccounts: "/desk/locked-accounts",
  sync: "/desk/sync",
  phone: "/phone",
  demoPhones: "/demo/phones",
  demoDocuments: "/demo/documents",
  demoRights: "/demo/rights",
} as const;

export const conversationPath = (publicId: string) => `${ROUTES.chat}/${publicId}`;
export const ticketPath = (number: string) => `${ROUTES.tickets}/${number}`;
export const approvalPath = (number: string) => `${ROUTES.approvals}/${number}`;
export const deskTicketPath = (number: string) => `${ROUTES.desk}/${number}`;
export const tracePath = (publicId: string) => `${ROUTES.trace}/${encodeURIComponent(publicId)}`;
export const demoDocumentPath = (code: string) => `${ROUTES.demoDocuments}/${code}`;
export const demoPersonPath = (code: string) => `${ROUTES.demoRights}/${code}`;
export const phonePath = (token: string) => `${ROUTES.phone}/${token}`;

/** Where a page that cannot be shown leads back to. */
export const BACK_TO = {
  chat: { to: ROUTES.chat, label: "Về trang chat" },
  tickets: { to: ROUTES.tickets, label: "Về danh sách ticket" },
  approvals: { to: ROUTES.approvals, label: "Về danh sách phê duyệt" },
  desk: { to: ROUTES.desk, label: "Về hàng đợi" },
  demoDocuments: { to: ROUTES.demoDocuments, label: "Về danh sách tài liệu" },
  demoRights: { to: ROUTES.demoRights, label: "Về cây phân quyền" },
} as const;
