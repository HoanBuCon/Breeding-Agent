import { describe, expect, it } from "vitest";
import { cn } from "./utils";

describe("cn", () => {
  it("keeps the text colour next to the table cell size", () => {
    expect(cn("text-primary-foreground", "text-cell")).toBe("text-primary-foreground text-cell");
  });
});
