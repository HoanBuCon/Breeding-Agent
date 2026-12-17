import { describe, expect, it } from "vitest";
import { isAllowedLink } from "./safeLinks";

describe("isAllowedLink", () => {
  it.each(["/tickets/INC-000123", "/approvals", "/approvals/APR-000045?x=1", "/chat/abc#top"])(
    "allows the in-app path %s",
    (href) => expect(isAllowedLink(href)).toBe(true),
  );

  it.each([
    "javascript:alert(1)",
    "JaVaScRiPt:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "https://evil.example/tickets/1",
    "http://evil.example",
    "//evil.example/tickets/1",
    "/\\evil.example",
    "/tickets/../../api/auth/logout",
    "/api/auth/logout",
    "/unknown",
    "tickets/1",
    " /tickets/1",
    "/tickets/1\n",
    "/\t/evil.example",
    "",
    undefined,
  ])("rejects %j", (href) => expect(isAllowedLink(href)).toBe(false));
});
