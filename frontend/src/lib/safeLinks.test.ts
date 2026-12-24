import { describe, expect, it } from "vitest";
import { isAllowedLink } from "./safeLinks";

describe("isAllowedLink", () => {
  it("allows paths of the app and nothing else", () => {
    for (const href of ["/tickets/INC-000123", "/approvals/APR-000045?x=1", "/chat/abc#top"]) {
      expect(isAllowedLink(href), href).toBe(true);
    }
    for (const href of [
      "JaVaScRiPt:alert(1)",
      "data:text/html,<script>alert(1)</script>",
      "https://evil.example/tickets/1",
      "//evil.example/tickets/1",
      "/\\evil.example",
      "/\t/evil.example",
      "/tickets/../../api/auth/logout",
      "/api/auth/logout",
      "/tickets/1\n",
      undefined,
    ]) {
      expect(isAllowedLink(href), String(href)).toBe(false);
    }
  });
});
