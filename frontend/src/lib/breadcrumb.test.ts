import { describe, expect, it } from "vitest";
import { breadcrumbFor, listReturnFrom } from "./breadcrumb";

describe("breadcrumbFor", () => {
  it("shows the section alone on a list page", () => {
    expect(breadcrumbFor("/tickets")).toEqual([{ label: "Ticket của tôi" }]);
  });

  it("links the list and ends with the ticket number on a detail page", () => {
    expect(breadcrumbFor("/desk/HD-2026-0012")).toEqual([
      { label: "Cổng IT" },
      { label: "Hàng đợi", to: "/desk" },
      { label: "HD-2026-0012" },
    ]);
  });

  it("covers approvals detail", () => {
    expect(breadcrumbFor("/approvals/APR-000045")).toEqual([
      { label: "Phê duyệt", to: "/approvals" },
      { label: "APR-000045" },
    ]);
  });

  it("decodes an escaped ticket number", () => {
    expect(breadcrumbFor("/tickets/INC%2D000123").at(-1)).toEqual({ label: "INC-000123" });
  });

  it("keeps the raw text of a malformed escape instead of throwing", () => {
    expect(breadcrumbFor("/tickets/%E0%A4%A").at(-1)).toEqual({ label: "%E0%A4%A" });
  });

  it.each(["/chat", "/chat/c1", "/login", "/change-password", "/"])("has no trail for %s", (path) => {
    expect(breadcrumbFor(path)).toEqual([]);
  });
});

describe("the way back to the list", () => {
  it("leads the list crumb to the filtered list the user came from", () => {
    const state = { from: "/desk?status=new&page=2&sort=priority" };
    expect(breadcrumbFor("/desk/INC-000001", state)[1]).toEqual({ label: "Hàng đợi", to: "/desk?status=new&page=2&sort=priority" });
    expect(breadcrumbFor("/tickets/INC-000001", { from: "/tickets?status=resolved" })[0]).toEqual({
      label: "Ticket của tôi",
      to: "/tickets?status=resolved",
    });
    expect(breadcrumbFor("/approvals/APR-000045", { from: "/approvals?tab=done" })[0]?.to).toBe("/approvals?tab=done");
  });

  it.each([
    undefined,
    null,
    "/desk",
    {},
    { from: 5 },
    { from: "https://evil.example/desk?x=1" },
    { from: "//evil.example" },
    { from: "/desk-other?x=1" },
    { from: "/tickets?status=new" },
    { from: "/deskx" },
  ])("falls back to the plain list for the state %j", (state) => {
    expect(breadcrumbFor("/desk/INC-000001", state)[1]?.to).toBe("/desk");
  });

  it("accepts the bare list path", () => {
    expect(listReturnFrom({ from: "/desk" }, "/desk")).toBe("/desk");
  });
});
