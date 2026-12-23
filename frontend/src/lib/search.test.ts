import { describe, expect, it } from "vitest";
import { SEARCH_MAX_CHARS } from "./limits";
import { cleanSearchText } from "./search";

describe("cleanSearchText", () => {
  it("keeps ordinary text, including Vietnamese and characters that are special in a pattern", () => {
    expect(cleanSearchText("Không vào được VPN")).toBe("Không vào được VPN");
    expect(cleanSearchText("100%_\\")).toBe("100%_\\");
  });

  it("turns control characters, NUL included, into spaces the server never sees", () => {
    const cleaned = cleanSearchText("vpn\u0000lỗi\u001f\u007fmạng\ttab\nxuống");
    expect(cleaned).toBe("vpn lỗi mạng tab xuống");
    expect(cleaned).not.toMatch(/\p{Cc}/u);
  });

  it("trims and collapses spaces", () => {
    expect(cleanSearchText("   a    b  ")).toBe("a b");
    expect(cleanSearchText("\u0000\u0001")).toBe("");
  });

  it("stops at 100 characters and does not split a character made of two UTF-16 units", () => {
    expect(cleanSearchText("a".repeat(150))).toHaveLength(SEARCH_MAX_CHARS);
    const emoji = cleanSearchText("\u{1F600}".repeat(150));
    expect(Array.from(emoji)).toHaveLength(SEARCH_MAX_CHARS);
    expect(emoji.endsWith("\u{1F600}")).toBe(true);
  });
});
