import { describe, expect, it } from "vitest";
import { pickBanner } from "./SystemBanner";

describe("pickBanner", () => {
  it("shows nothing when all is well", () => expect(pickBanner({ streamLost: false, demoMode: false })).toBeNull());
  it("shows demo mode alone", () => expect(pickBanner({ streamLost: false, demoMode: true })).toBe("demo"));
  it("shows only the lost connection when both apply", () => {
    expect(pickBanner({ streamLost: true, demoMode: true })).toBe("stream_lost");
  });
});
