/** Same limits as the server (services/identity/authentication.py), so most refusals show before a request. */
export const MIN_PASSWORD_LENGTH = 12;
export const MAX_PASSWORD_LENGTH = 128;

export const WRONG_CURRENT_PASSWORD_CODE = "wrong_current_password";
export const WEAK_PASSWORD_CODE = "weak_password";

export function newPasswordProblem(next: string, current: string): string | null {
  if (next === "") return "Hãy nhập mật khẩu mới.";
  if (next.length < MIN_PASSWORD_LENGTH || next.length > MAX_PASSWORD_LENGTH) {
    return `Mật khẩu mới cần từ ${MIN_PASSWORD_LENGTH} đến ${MAX_PASSWORD_LENGTH} ký tự.`;
  }
  if (next === current) return "Mật khẩu mới phải khác mật khẩu hiện tại.";
  return null;
}

export function confirmProblem(next: string, confirm: string): string | null {
  if (confirm === "") return "Hãy nhập lại mật khẩu mới.";
  return confirm === next ? null : "Hai mật khẩu mới chưa khớp. Hãy nhập lại cho giống nhau.";
}
