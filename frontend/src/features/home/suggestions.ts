/** Sentences for services the system has (SRS 3.1); choosing one only fills the box, so it can be edited before sending. */
export const SIGNED_IN_SUGGESTIONS = [
  { label: "Quên mật khẩu", text: "Tôi quên mật khẩu, cần đặt lại." },
  { label: "Tài khoản bị khóa", text: "Tài khoản của tôi bị khóa." },
  { label: "Xin quyền thư mục", text: "Tôi cần quyền vào thư mục dùng chung: " },
  { label: "Cài phần mềm", text: "Tôi cần cài thêm phần mềm: " },
  { label: "VPN không kết nối", text: "VPN trên máy tôi không kết nối được." },
  { label: "Hỏi quy định", text: "Quy định về mật khẩu của công ty thế nào?" },
] as const;

/** A visitor has no account yet in use: only what works before signing in. */
export const VISITOR_SUGGESTIONS = [
  { label: "Quên mật khẩu", text: "Tôi quên mật khẩu, cần đặt lại." },
  { label: "Tài khoản bị khóa", text: "Tài khoản của tôi bị khóa." },
  { label: "VPN không kết nối", text: "VPN trên máy tôi không kết nối được." },
] as const;
