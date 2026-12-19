import { describe, expect, it } from "vitest";
import { MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, confirmProblem, newPasswordProblem } from "./passwordRules";

describe("newPasswordProblem", () => {
  it("accepts exactly the length the server accepts", () => {
    expect(newPasswordProblem("a".repeat(MIN_PASSWORD_LENGTH), "old")).toBeNull();
    expect(newPasswordProblem("a".repeat(MAX_PASSWORD_LENGTH), "old")).toBeNull();
  });
  it("refuses one character short or over", () => {
    expect(newPasswordProblem("a".repeat(MIN_PASSWORD_LENGTH - 1), "old")).toMatch(/từ 10 đến 128/);
    expect(newPasswordProblem("a".repeat(MAX_PASSWORD_LENGTH + 1), "old")).toMatch(/từ 10 đến 128/);
  });
  it("asks for a value before judging it", () => expect(newPasswordProblem("", "old")).toBe("Hãy nhập mật khẩu mới."));
  it("refuses the current password again", () => {
    expect(newPasswordProblem("mat-khau-cu-1", "mat-khau-cu-1")).toBe("Mật khẩu mới phải khác mật khẩu hiện tại.");
  });
});

describe("confirmProblem", () => {
  it("asks for the repeat, then compares", () => {
    expect(confirmProblem("abc", "")).toBe("Hãy nhập lại mật khẩu mới.");
    expect(confirmProblem("abc", "abd")).toMatch(/chưa khớp/);
    expect(confirmProblem("abc", "abc")).toBeNull();
  });
});
