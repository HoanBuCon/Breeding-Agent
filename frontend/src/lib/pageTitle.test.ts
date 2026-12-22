import { describe, expect, it } from "vitest";
import { pageTitle } from "./pageTitle";

describe("pageTitle", () => {
  it.each([
    ["/", "Trang chủ · Agent 67"],
    ["/desk", "Hàng đợi · Agent 67"],
    ["/desk/INC-000123", "INC-000123 · Agent 67"],
    ["/tickets", "Ticket của tôi · Agent 67"],
    ["/desk/audit", "Nhật ký kiểm toán · Agent 67"],
  ])("names the tab of %s", (path, title) => {
    expect(pageTitle(path)).toBe(title);
  });

  it("never shows the old name", () => {
    for (const path of ["/", "/chat", "/chat/c1", "/login", "/people", "/nowhere"]) {
      expect(pageTitle(path)).toContain("Agent 67");
      expect(pageTitle(path)).not.toContain("Helpdesk");
    }
  });
});
