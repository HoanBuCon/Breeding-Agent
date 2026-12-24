const PHONE_REQUIRED = "Hãy nhập số điện thoại.";
const PHONE_INVALID = "Số di động chưa đúng, ví dụ 0912 345 678.";
// The server checks the same pattern; 000 is the unassigned range the demo data uses.
const MOBILE = /^(?:\+84|0)(?:[35789]\d{8}|000\d{7})$/;

export function phoneProblem(value: string): string | null {
  const typed = value.replaceAll(" ", "");
  if (typed === "") return PHONE_REQUIRED;
  return MOBILE.test(typed) ? null : PHONE_INVALID;
}
