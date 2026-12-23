import { describe, expect, it } from "vitest";
import { decideScroll, isNearBottom } from "./scroll";

const metrics = (distanceFromEnd: number) => ({
  scrollHeight: 1000,
  clientHeight: 400,
  scrollTop: 600 - distanceFromEnd,
});

describe("isNearBottom", () => {
  it("follows at exactly 80 px from the end", () => expect(isNearBottom(metrics(80))).toBe(true));
  it("stops following at 81 px", () => expect(isNearBottom(metrics(81))).toBe(false));
  it("follows at the very end", () => expect(isNearBottom(metrics(0))).toBe(true));
});

describe("decideScroll", () => {
  it("follows an own message even when the reader is far up", () => {
    expect(decideScroll({ ownMessage: true, nearBottom: false })).toBe("follow");
  });
  it("only notifies for other content when the reader is far up", () => {
    expect(decideScroll({ ownMessage: false, nearBottom: false })).toBe("notify");
    expect(decideScroll({ ownMessage: false, nearBottom: true })).toBe("follow");
  });
});
