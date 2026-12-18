import { describe, expect, it } from "vitest";
import {
  APPROVAL_ACTION_LABEL,
  APPROVAL_STATUS_LABEL,
  APPROVAL_STATUSES,
  approvalActionLabel,
  approvalDetailLabel,
  approvalStatusLabel,
  categoryText,
  channelLabel,
  describeEventPayload,
  eventLabel,
  formatDateTime,
  groupLabel,
  impactLabel,
  PROCESSED_APPROVAL_STATUSES,
  roleLabel,
  statusLabel,
  UNKNOWN_LABEL,
  urgencyLabel,
  verificationLabel,
} from "./format";

describe("label tables", () => {
  it.each([
    [verificationLabel, "session", "Đã đăng nhập"],
    [verificationLabel, "otp", "Xác minh bằng OTP"],
    [verificationLabel, "claimed", "Tự khai"],
    [verificationLabel, "none", "Chưa xác minh"],
    [channelLabel, "portal", "Cổng thông tin"],
    [channelLabel, "agent", "Trợ lý AI"],
    [groupLabel, "L2_NETWORK", "L2 mạng"],
    [impactLabel, "single_blocked", "Một người, bị chặn việc"],
    [urgencyLabel, "high", "Cao"],
    [roleLabel, "it_agent", "Kỹ thuật viên IT"],
    [statusLabel, "pending_user", "Chờ người yêu cầu"],
    [approvalStatusLabel, "execution_failed", "Đã duyệt, thực hiện lỗi"],
  ])("%o translates %s", (translate, value, expected) => {
    expect(translate(value)).toBe(expected);
  });

  it.each([
    verificationLabel,
    channelLabel,
    groupLabel,
    impactLabel,
    urgencyLabel,
    roleLabel,
    statusLabel,
    approvalStatusLabel,
  ])("%o shows a neutral label, not the raw key, for an unknown value", (translate) => {
    expect(translate("some_new_value")).toBe(UNKNOWN_LABEL);
    expect(translate(null)).toBe(UNKNOWN_LABEL);
    expect(translate(undefined)).toBe(UNKNOWN_LABEL);
  });

  it.each(["constructor", "toString", "__proto__", "hasOwnProperty"])("never resolves %s to something from Object.prototype", (key) => {
    for (const translate of [verificationLabel, channelLabel, groupLabel, impactLabel, urgencyLabel, roleLabel, statusLabel, approvalStatusLabel]) {
      expect(translate(key)).toBe(UNKNOWN_LABEL);
    }
    expect(approvalDetailLabel(key)).toBe("Thông tin thêm");
    expect(eventLabel(key)).toBe("Sự kiện khác");
  });

  it("translates ticket event types and shows a neutral label for a new one", () => {
    expect(eventLabel("auto_closed")).toBe("Tự động đóng");
    expect(eventLabel("created")).toBe("Tạo ticket");
    expect(eventLabel("brand_new_event")).toBe("Sự kiện khác");
  });

  it("names category and subcategory in Vietnamese", () => {
    expect(categoryText("other", "other")).toBe("Khác / Khác");
    expect(categoryText("network", "vpn_connect")).toBe("Mạng / Kết nối VPN");
    expect(categoryText("network", "made_up")).toBe(`Mạng / ${UNKNOWN_LABEL}`);
  });

  it("labels the approval details and hides keys it does not know", () => {
    expect(approvalDetailLabel("resource_name")).toBe("Tài nguyên");
    expect(approvalDetailLabel("resource_code")).toBe("Mã tài nguyên");
    expect(approvalDetailLabel("item_name")).toBe("Hạng mục");
    expect(approvalDetailLabel("internal_flag")).toBe("Thông tin thêm");
  });
});

describe("describeEventPayload", () => {
  it("describes a status change with labels", () => {
    expect(describeEventPayload({ from: "new", to: "in_progress", note: "Đã nhận" })).toBe("Mới sang Đang xử lý · Đã nhận");
  });

  it("writes a priority change in words, not as a key", () => {
    expect(describeEventPayload({ priority: "P4" })).toBe("Ưu tiên P4 (thấp)");
  });

  it("translates an approval outcome and leaves unknown keys out", () => {
    expect(describeEventPayload({ approval_number: "APR-000001", outcome: "rejected", secret_key: "x" })).toBe(
      "Phê duyệt APR-000001 · Đã từ chối",
    );
  });

  it("is empty for an empty payload", () => {
    expect(describeEventPayload({})).toBe("");
  });
});

describe("formatDateTime", () => {
  it("uses dd/MM/yyyy HH:mm in Vietnam time with a four-digit year", () => {
    expect(formatDateTime("2026-12-16T08:05:00Z")).toBe("16/12/2026 15:05");
  });

  it("rolls over to the next day for a late UTC time", () => {
    expect(formatDateTime("2026-12-31T20:30:00Z")).toBe("01/01/2027 03:30");
  });

  it("shows midnight as 00:00, not 24:00", () => {
    expect(formatDateTime("2026-12-16T17:00:00Z")).toBe("17/12/2026 00:00");
  });

  it("is empty for a missing value and returns an unparseable one as it is", () => {
    expect(formatDateTime(null)).toBe("");
    expect(formatDateTime("not a date")).toBe("not a date");
  });
});

describe("approval labels", () => {
  it("covers every status and action type of the API, with a Vietnamese label for each", () => {
    expect([...APPROVAL_STATUSES].sort()).toEqual(["approved", "executed", "execution_failed", "expired", "pending", "rejected"]);
    for (const status of APPROVAL_STATUSES) {
      expect(approvalStatusLabel(status)).toBe(APPROVAL_STATUS_LABEL[status]);
      expect(approvalStatusLabel(status)).not.toBe(UNKNOWN_LABEL);
    }
    expect(Object.keys(APPROVAL_ACTION_LABEL).sort()).toEqual(["fulfil_catalog_item", "grant_access"]);
    expect(approvalActionLabel("grant_access")).toBe("Cấp quyền truy cập");
    expect(approvalActionLabel("fulfil_catalog_item")).toBe("Cấp phát hạng mục từ danh mục");
  });

  it("gives each status and each action its own label", () => {
    expect(new Set(Object.values(APPROVAL_STATUS_LABEL)).size).toBe(APPROVAL_STATUSES.length);
    expect(new Set(Object.values(APPROVAL_ACTION_LABEL)).size).toBe(Object.keys(APPROVAL_ACTION_LABEL).length);
  });

  it("shows a neutral label for an action type it does not know", () => {
    expect(approvalActionLabel("made_up")).toBe(UNKNOWN_LABEL);
    expect(approvalActionLabel("constructor")).toBe(UNKNOWN_LABEL);
    expect(approvalActionLabel(null)).toBe(UNKNOWN_LABEL);
  });

  it("lists as processed every status except pending", () => {
    expect(PROCESSED_APPROVAL_STATUSES).not.toContain("pending");
    expect([...PROCESSED_APPROVAL_STATUSES].sort()).toEqual(["approved", "executed", "execution_failed", "expired", "rejected"]);
  });
});
