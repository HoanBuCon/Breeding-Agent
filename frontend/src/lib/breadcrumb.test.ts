import { describe, expect, it } from "vitest";
import { breadcrumbFor } from "./breadcrumb";

describe("breadcrumbFor", () => {
  it("keeps the raw text of a malformed escape instead of throwing", () => {
    expect(breadcrumbFor("/tickets/%E0%A4%A").at(-1)).toEqual({ label: "%E0%A4%A" });
  });

  it("goes back only to the list of the same section, whatever the navigation state holds", () => {
    for (const from of ["https://evil.example/desk?x=1", "//evil.example", "/desk-other?x=1", "/tickets?status=new"]) {
      expect(breadcrumbFor("/desk/INC-000001", { from })[0]?.to).toBe("/desk");
    }
  });
});
