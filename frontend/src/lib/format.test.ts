import { describe, expect, it } from "vitest";
import { formatDateTime } from "./format";
import { approvalActionLabel, statusLabel, UNKNOWN_LABEL } from "./labels";

describe("formatDateTime", () => {
  it("shows Vietnam time as dd/MM/yyyy HH:mm, across midnight too", () => {
    expect(formatDateTime("2026-12-31T20:30:00Z")).toBe("01/01/2027 03:30");
    expect(formatDateTime("2026-12-16T17:00:00Z")).toBe("17/12/2026 00:00");
    expect(formatDateTime(null)).toBe("");
    expect(formatDateTime("not a date")).toBe("not a date");
  });
});

describe("labels", () => {
  it("shows a neutral label for a code it does not know, never the code or an Object member", () => {
    for (const code of ["some_new_value", "constructor", "__proto__", null]) {
      expect(statusLabel(code)).toBe(UNKNOWN_LABEL);
      expect(approvalActionLabel(code)).toBe(UNKNOWN_LABEL);
    }
  });
});
